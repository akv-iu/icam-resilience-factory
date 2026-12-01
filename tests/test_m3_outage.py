"""Real enterprise-link outages. No network control is exposed by the Flask API.

D01 uses the SAME T08 assertion as baseline and must fail it, rather than xfail.
The watcher is a real subprocess; every fixture stops it and restores the proxy.
"""
import subprocess
import sys
import time

import httpx
import jwt
import pytest

from api.app import create_app
from lab.policy import STATE_FILE, access_error, read_state
from lab.sync import ENTERPRISE_SYNC_URL, ENTERPRISE_URL, sync

BOB_HQ_ID = "e0000000-0000-4000-8000-000000000b0b"
ALICE_HQ_ID = "e0000000-0000-4000-8000-00000000a11c"
ALICE_EDGE_ID = "a11ce000-0000-4000-8000-000000000001"
PROBE = f"{ENTERPRISE_SYNC_URL}/realms/enterprise/.well-known/openid-configuration"


def wait_until(condition, timeout=15):
    deadline = time.monotonic() + timeout
    while True:
        if condition():
            return
        if time.monotonic() >= deadline:
            raise AssertionError(f"condition not reached within {timeout}s")
        time.sleep(0.1)


@pytest.fixture
def outage_lab(oidc, enterprise_ready, request, record_step):
    with httpx.Client(base_url="http://localhost:8474", timeout=3) as control:
        control.post("/reset").raise_for_status()
        assert sync() == [], "lab must start at the enterprise baseline"
        started = time.time()
        log_path = STATE_FILE.parent / f"{request.node.name}-watch.log"
        with log_path.open("w") as log:
            worker = subprocess.Popen(
                [sys.executable, "-m", "lab.sync", "--watch", "--mode", request.config.getoption("--sync-mode")],
                stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                wait_until(lambda: read_state().get("last_success", 0) > started)
                yield control
            finally:
                worker.terminate()
                try:
                    worker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait(timeout=5)
                control.post("/reset").raise_for_status()
                sync()  # also repairs D01 if the failed assertion left a stale role
                remaining = sync()
                proxy_enabled = control.get("/proxies/enterprise-sync").json()["enabled"]
                assert remaining == [], "cleanup must leave edge and HQ in sync"
                assert proxy_enabled is True
                record_step("Fixture cleanup", "Proxy restored, watcher stopped, edge matches HQ",
                            {"worker_stopped": worker.poll() is not None, "proxy_enabled": proxy_enabled, "sync_changes": remaining})


def disconnect(control, record_step=None):
    httpx.get(PROBE, timeout=2).raise_for_status()
    control.post("/proxies/enterprise-sync", json={"enabled": False}).raise_for_status()
    with pytest.raises(httpx.TransportError) as failure:
        httpx.get(PROBE, timeout=1)
    # HQ is still running. This is specifically a cut sync path, not a crashed IdP.
    httpx.get(f"{ENTERPRISE_URL}/realms/enterprise/.well-known/openid-configuration", timeout=2).raise_for_status()
    wait_until(lambda: read_state().get("healthy") is False, timeout=5)
    if record_step:
        record_step("Cut enterprise sync link and independently probe it", "Proxy unreachable; HQ available; unhealthy sync",
                    {"proxy_probe_error": type(failure.value).__name__, "sync_healthy": read_state()["healthy"],
                     "last_success": read_state()["last_success"]})
    return read_state()["last_success"]


def reconnect(control):
    started = time.monotonic()
    after = time.time()
    control.post("/proxies/enterprise-sync", json={"enabled": True}).raise_for_status()
    httpx.get(PROBE, timeout=2).raise_for_status()
    wait_until(lambda: read_state().get("healthy") is True and read_state().get("last_success", 0) > after,
               timeout=max(0, 15 - (time.monotonic() - started)))
    elapsed = time.monotonic() - started
    assert elapsed <= 15, "reconciliation exceeded the lab's 15-second deadline"
    return elapsed


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def claims(token):
    return jwt.decode(token, options={"verify_signature": False})


def test_t05_new_local_login_survives_enterprise_outage(api, login, outage_lab, record_step):
    last_success = disconnect(outage_lab, record_step)
    token = login("alice")["access_token"]  # a NEW login, not a session retained before the cut
    response = api.get("/api/me", headers=bearer(token))
    record_step("New edge login during outage, then /api/me", {"status": 200, "subject": ALICE_EDGE_ID},
                {"status": response.status_code, "body": response.json})
    assert response.status_code == 200, response.json
    assert response.json["sub"] == ALICE_EDGE_ID
    assert read_state()["last_success"] == last_success, "failed sync must not refresh the budget"


def test_t06_offline_admin_unknown_and_disabled_users_are_denied(api, login, edge_admin, outage_lab):
    bob = login("bob")["access_token"]
    alice = login("alice")["access_token"]
    assert api.get("/api/admin", headers=bearer(bob)).status_code == 200
    disconnect(outage_lab)
    response = api.get("/api/admin", headers=bearer(bob))
    assert response.status_code == 403
    assert response.json == {"error": "sync_policy_denied", "reason": "privileged_access_requires_healthy_sync"}
    assert api.get("/api/me", headers=bearer(bob)).status_code == 200
    assert login("not-enrolled", password="synthetic-unknown-user") is None
    local = edge_admin.get(f"/users/{ALICE_EDGE_ID}").json()
    try:
        edge_admin.put(f"/users/{ALICE_EDGE_ID}", json={**local, "enabled": False})
        response = api.get("/api/me", headers=bearer(alice))
        assert response.status_code == 401
        assert response.json["reason"] == "inactive_user_or_session"
        assert login("alice") is None
    finally:
        edge_admin.put(f"/users/{ALICE_EDGE_ID}", json=local)


def test_t07_freshness_expiry_and_recovery_with_valid_real_token(api, login, outage_lab, record_step):
    token = login("alice")["access_token"]
    assert api.get("/api/me", headers=bearer(token)).status_code == 200
    last_success = disconnect(outage_lab)
    # Only the policy clock advances. JWT expiry and signature checks still use real time.
    expired_policy = create_app(policy_check=lambda role: access_error(
        role, clock=lambda: last_success + 120)).test_client()
    response = expired_policy.get("/api/me", headers=bearer(token))
    record_step("Advance only the policy clock to the 120-second boundary", {"status": 403, "reason": "sync_freshness_expired"},
                {"status": response.status_code, "body": response.json, "jwt_still_unexpired": claims(token)["exp"] > time.time()})
    assert claims(token)["exp"] > time.time()
    assert response.status_code == 403
    assert response.json == {"error": "sync_policy_denied", "reason": "sync_freshness_expired"}
    reconnect(outage_lab)
    assert expired_policy.get("/api/me", headers=bearer(token)).status_code == 200


def test_t08_revocation_during_outage_denies_old_admin_token(api, login, hq, edge_admin, outage_lab, record_step):
    before = login("bob")["access_token"]
    positive = api.get("/api/admin", headers=bearer(before))
    record_step("Admin positive control before outage", {"status": 200}, {"status": positive.status_code})
    assert positive.status_code == 200
    disconnect(outage_lab, record_step)
    group = next(g["id"] for g in hq.get("/groups").json() if g["name"] == "mission-admins")
    try:
        hq.delete(f"/users/{BOB_HQ_ID}/groups/{group}")
        current_groups = [g["name"] for g in hq.get(f"/users/{BOB_HQ_ID}/groups").json()]
        record_step("Revoke Bob's HQ admin membership during outage", "mission-admins absent", {"hq_groups": current_groups})
        assert "mission-admins" not in current_groups
        # Mint just before reconnection to keep expiry separate from revocation.
        old_token = login("bob")["access_token"]
        assert "admin" in claims(old_token)["realm_access"]["roles"]
        assert claims(old_token)["exp"] - time.time() > 20
        elapsed = reconnect(outage_lab)
        response = api.get("/api/admin", headers=bearer(old_token))
        record_step("Reconnect, reconcile, then use the old admin token", {"status": 403, "reason": "insufficient_role", "deadline_seconds": 15},
                    {"status": response.status_code, "body": response.json, "recovery_seconds": round(elapsed, 3),
                     "roles_in_old_token": claims(old_token)["realm_access"]["roles"],
                     "token_unexpired": claims(old_token)["exp"] > time.time()})
        assert claims(old_token)["exp"] > time.time(), "denial must not come from token expiry"
        assert response.status_code == 403, "T08: revoked admin privilege survived reconnection"
        assert response.json == {"error": "insufficient_role", "required_role": "admin"}
        assert api.get("/api/me", headers=bearer(old_token)).status_code == 200
        assert "admin" not in claims(login("bob")["access_token"])["realm_access"]["roles"]
        print(f"T08: old token denied admin after {elapsed:.3f}s recovery; token still unexpired")
    finally:
        hq.put(f"/users/{BOB_HQ_ID}/groups/{group}")


def test_t09_disabling_at_hq_during_outage_ends_edge_access(api, login, hq, outage_lab, record_step):
    original = hq.get(f"/users/{ALICE_HQ_ID}").json()
    disconnect(outage_lab)
    try:
        hq.put(f"/users/{ALICE_HQ_ID}", json={**original, "enabled": False})
        old_token = login("alice")["access_token"]  # HQ's change cannot yet be learned at edge
        assert api.get("/api/me", headers=bearer(old_token)).status_code == 200
        elapsed = reconnect(outage_lab)
        response = api.get("/api/me", headers=bearer(old_token))
        record_step("Reconcile HQ disabling after reconnect", {"status": 401, "deadline_seconds": 15},
                    {"status": response.status_code, "body": response.json, "recovery_seconds": round(elapsed, 3),
                     "token_unexpired": claims(old_token)["exp"] > time.time()})
        assert claims(old_token)["exp"] > time.time()
        assert response.status_code == 401
        assert response.json["reason"] == "inactive_user_or_session"
        assert login("alice") is None
        print(f"T09: disabled account denied after {elapsed:.3f}s recovery; token still unexpired")
    finally:
        hq.put(f"/users/{ALICE_HQ_ID}", json=original)


def test_r06_latency_and_repeated_interruptions(api, login, outage_lab):
    token = login("alice")["access_token"]
    outage_lab.post("/proxies/enterprise-sync/toxics", json={
        "name": "lab-latency", "type": "latency", "stream": "downstream", "toxicity": 1,
        "attributes": {"latency": 100, "jitter": 0},
    }).raise_for_status()
    started = time.monotonic()
    httpx.get(PROBE, timeout=3).raise_for_status()
    assert time.monotonic() - started >= 0.09, "latency must be measured, not just configured"
    after = time.time()
    wait_until(lambda: read_state().get("last_success", 0) > after)
    outage_lab.delete("/proxies/enterprise-sync/toxics/lab-latency").raise_for_status()
    for _ in range(2):
        disconnect(outage_lab)
        assert api.get("/api/me", headers=bearer(token)).status_code == 200
        reconnect(outage_lab)
    assert sync() == [], "retries must converge without duplicate changes"


def test_t05_expired_real_token_is_refused_offline(api, login, outage_lab):
    token = login("alice")["access_token"]
    assert api.get("/api/me", headers=bearer(token)).status_code == 200
    disconnect(outage_lab)
    started = time.monotonic()
    while remaining := claims(token)["exp"] - time.time():
        if remaining <= 0:
            break
        time.sleep(min(0.5, remaining))
    response = api.get("/api/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json == {"error": "invalid_token", "reason": "ExpiredSignatureError"}
    print(f"T05: real Keycloak token expired during confirmed outage; waited {time.monotonic() - started:.3f}s")

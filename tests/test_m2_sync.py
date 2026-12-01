"""Milestone 2: enterprise (HQ) is the source of truth; the sync makes the edge follow it.

The tests act as an HQ admin through the `qa-harness` service account: they add a
person, change a group, disable an account. Then they run the real sync and check
the edge against answers known before the test runs. Every test restores the lab,
and the module checks that edge and HQ match before AND after (cleanup verified).
No network outage yet; that's Milestone 3.
"""
import secrets
import time

import httpx
import jwt
import pytest

from lab.sync import EDGE_URL, ENTERPRISE_URL, admin_client, find_edge_user, lab_env, sync

ALICE_HQ_ID = "e0000000-0000-4000-8000-00000000a11c"
BOB_HQ_ID = "e0000000-0000-4000-8000-000000000b0b"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def claims_of(token):
    """Read a token's contents without checking it (the API does the checking)."""
    return jwt.decode(token, options={"verify_signature": False})


@pytest.fixture(scope="module")
def hq(oidc, enterprise_ready):
    return admin_client(ENTERPRISE_URL, "enterprise", "qa-harness", lab_env()["QA_HARNESS_SECRET"])


@pytest.fixture(scope="module")
def edge_admin(oidc):
    return admin_client(EDGE_URL, "edge", "edge-sync", lab_env()["EDGE_SYNC_SECRET"])


@pytest.fixture(scope="module", autouse=True)
def lab_in_sync(hq, edge_admin):
    assert sync() == [], "Lab not at baseline: the edge already differs from HQ before the tests"
    yield
    assert sync() == [], "Cleanup failed: the edge differs from HQ after the tests"


def group_id(hq, name):
    return next(group["id"] for group in hq.get("/groups").json() if group["name"] == name)


def set_enabled(client, user_id, enabled):
    user = client.get(f"/users/{user_id}").json()  # send the full record back so nothing else is lost
    user["enabled"] = enabled
    client.put(f"/users/{user_id}", json=user)


@pytest.fixture
def new_hq_person(hq, edge_admin):
    """Creates synthetic people at HQ; removes them from HQ and the edge afterwards."""
    created = []

    def make(groups):
        username = f"qa-{secrets.token_hex(3)}"
        response = hq.post("/users", json={
            "username": username, "enabled": True, "firstName": "QA", "lastName": "Synthetic",
            "email": f"{username}@example.com",
        })
        hq_id = response.headers["location"].rsplit("/", 1)[-1]
        for group in groups:
            hq.put(f"/users/{hq_id}/groups/{group_id(hq, group)}")
        created.append(hq_id)
        return username, hq_id

    yield make
    for hq_id in created:
        try:
            hq.delete(f"/users/{hq_id}")
        except httpx.HTTPStatusError:
            pass  # the test already removed this person from HQ
        local = find_edge_user(edge_admin, hq_id)
        if local:
            edge_admin.delete(f"/users/{local['id']}")


def test_t04_new_hq_person_is_provisioned_once(edge_admin, new_hq_person):
    username, hq_id = new_hq_person(groups=["field-operators"])

    assert sync() == [f"{username}: created at edge (no password; enrolled separately)", f"{username}: added role user"]
    assert sync() == [], "second sync must change nothing (idempotent)"

    matches = edge_admin.get("/users", params={"q": f"enterprise_id:{hq_id}"}).json()
    assert len(matches) == 1, "exactly one edge account per HQ person (no duplicates)"
    edge_user = matches[0]
    roles = {r["name"] for r in edge_admin.get(f"/users/{edge_user['id']}/role-mappings/realm").json()}
    assert roles & {"user", "admin"} == {"user"}, "field-operators maps to the user role only"
    assert edge_admin.get(f"/users/{edge_user['id']}/credentials").json() == [], "no password was copied"


def test_r02_person_removed_at_hq_is_disabled_at_edge(hq, edge_admin, new_hq_person):
    username, hq_id = new_hq_person(groups=["field-operators"])
    sync()
    hq.delete(f"/users/{hq_id}")

    assert sync() == [f"{username}: disabled (no longer at enterprise)"]
    assert find_edge_user(edge_admin, hq_id)["enabled"] is False


def test_role_revoked_at_hq_stops_existing_edge_token(api, hq, login):
    old_token = login("bob")["access_token"]
    old_claims = claims_of(old_token)
    # Guard against a false pass: the old token claims admin and has time left,
    # so a 403 below can't come from expiry or a missing role in the token.
    assert "admin" in old_claims["realm_access"]["roles"]
    assert old_claims["exp"] - time.time() > 20
    assert api.get("/api/admin", headers=bearer(old_token)).status_code == 200

    admins = group_id(hq, "mission-admins")
    hq.delete(f"/users/{BOB_HQ_ID}/groups/{admins}")
    try:
        assert sync() == ["bob: removed role admin"]
        assert api.get("/api/admin", headers=bearer(old_token)).status_code == 403
        assert api.get("/api/me", headers=bearer(old_token)).status_code == 200, "still an ordinary user"
        assert "admin" not in claims_of(login("bob")["access_token"])["realm_access"]["roles"]
        assert old_claims["exp"] > time.time(), "old token was still unexpired during every check above"
    finally:
        hq.put(f"/users/{BOB_HQ_ID}/groups/{admins}")
        sync()


def test_person_disabled_at_hq_loses_edge_access(api, hq, login):
    old_token = login("alice")["access_token"]
    assert api.get("/api/me", headers=bearer(old_token)).status_code == 200

    set_enabled(hq, ALICE_HQ_ID, False)
    try:
        assert sync() == ["alice: disabled"]
        response = api.get("/api/me", headers=bearer(old_token))
        assert response.status_code == 401
        assert response.json == {"error": "invalid_token", "reason": "inactive_user_or_session"}
        assert login("alice") is None, "a new login at the edge must be refused"
    finally:
        set_enabled(hq, ALICE_HQ_ID, True)
        sync()

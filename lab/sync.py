"""Milestone 2: one-way sync from ENTERPRISE (headquarters, authoritative) to EDGE (field base).

What it copies: who exists, whether their account is enabled, and their access
(enterprise group -> edge role, via the explicit table below).
What it never copies: passwords. People enroll a credential at the edge separately.
People are matched by the enterprise's permanent user ID, stored on the edge
account as `enterprise_id`, never by name or email (those can change).
Safe to re-run: when nothing changed at HQ, a run changes nothing (idempotent).

Run it:  .venv\\Scripts\\python.exe lab\\sync.py
"""
import argparse
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import httpx

# Preserve the documented `python lab/sync.py` entry point as well as `python -m lab.sync`.
if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lab.policy import HEALTH_SECONDS, STATE_FILE, record_sync

ENTERPRISE_URL = "http://localhost:8081"
ENTERPRISE_SYNC_URL = "http://localhost:8082"  # no direct-HQ fallback during a proxy outage
EDGE_URL = "http://localhost:8080"
SYNC_MODES = ("baseline", "D01")
# Explicit mapping. A group not listed here grants nothing at the edge (fail closed).
GROUP_TO_ROLE = {"field-operators": "user", "mission-admins": "admin"}
MANAGED_ROLES = set(GROUP_TO_ROLE.values())  # the sync never touches any other edge role


def lab_env():
    """Read lab settings from the git-ignored .env file (KEY=value lines)."""
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        raise RuntimeError("Missing .env. Run: Copy-Item .env.example .env")
    lines = env_file.read_text().splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs}


def admin_client(base_url, realm, client_id, secret):
    """Admin-API client for one realm, logged in as a service account (client credentials).

    Every error response raises, so a failed step can never look like success.
    """
    token = httpx.post(
        f"{base_url}/realms/{realm}/protocol/openid-connect/token",
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": secret},
        timeout=10,
    )
    token.raise_for_status()
    # ponytail: one token per run (it lives 60+ s; a run takes seconds). Refresh it if runs get long.
    return httpx.Client(
        base_url=f"{base_url}/admin/realms/{realm}",
        headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        timeout=10,
        event_hooks={"response": [lambda response: response.raise_for_status()]},
    )


def find_edge_user(edge, enterprise_id):
    """The edge account mapped to this enterprise ID, or None. Duplicates are an error, not a guess."""
    matches = edge.get("/users", params={"q": f"enterprise_id:{enterprise_id}", "briefRepresentation": "false"}).json()
    if len(matches) > 1:
        raise RuntimeError(f"{len(matches)} edge accounts claim enterprise ID {enterprise_id}")
    return matches[0] if matches else None


def sync(enterprise=None, edge=None, *, mode="baseline", state_file=STATE_FILE):
    """Make the edge match enterprise. Returns the list of changes made ([] = already in sync).

    shortcut: not atomic across people; add snapshot commits if the lab grows beyond serial runs.
    If a step fails midway, earlier changes stay
    applied and the error is raised; re-running converges because every step is idempotent.
    """
    if mode not in SYNC_MODES:
        raise ValueError(f"Sync mode must be one of {SYNC_MODES}")
    try:
        with ExitStack() as clients:
            if enterprise is None or edge is None:
                env = lab_env()
            if enterprise is None:
                enterprise = clients.enter_context(admin_client(
                    ENTERPRISE_SYNC_URL, "enterprise", "edge-sync", env["ENTERPRISE_SYNC_SECRET"]))
            if edge is None:
                edge = clients.enter_context(admin_client(
                    EDGE_URL, "edge", "edge-sync", env["EDGE_SYNC_SECRET"]))
            changes = apply_sync(enterprise, edge, mode)
        record_sync(True, path=state_file)
        return changes
    except Exception:
        record_sync(False, path=state_file)
        raise


def apply_sync(enterprise, edge, mode):
    """Apply one lab snapshot; the caller publishes freshness only after all writes succeed."""
    changes = []
    at_hq = set()

    # shortcut: reads up to 1000 people in one page; add paging for a bigger directory.
    for person in enterprise.get("/users", params={"briefRepresentation": "false", "max": 1000}).json():
        at_hq.add(person["id"])
        name = person["username"]
        groups = {group["name"] for group in enterprise.get(f"/users/{person['id']}/groups").json()}
        wanted_roles = {GROUP_TO_ROLE[group] for group in groups if group in GROUP_TO_ROLE}

        local = find_edge_user(edge, person["id"])
        if local is None:  # provisioning
            edge.post("/users", json={
                "username": name,
                "enabled": person["enabled"],
                "firstName": person.get("firstName"),
                "lastName": person.get("lastName"),
                "email": person.get("email"),
                "emailVerified": person.get("emailVerified", False),
                "attributes": {"enterprise_id": [person["id"]]},
            })
            changes.append(f"{name}: created at edge (no password; enrolled separately)")
            local = find_edge_user(edge, person["id"])
        elif local["enabled"] != person["enabled"]:  # update: account switched on/off at HQ
            local["enabled"] = person["enabled"]
            edge.put(f"/users/{local['id']}", json=local)  # full record back, so nothing else is lost
            changes.append(f"{name}: {'enabled' if person['enabled'] else 'disabled'}")

        mappings = f"/users/{local['id']}/role-mappings/realm"
        assigned = {role["name"]: role for role in edge.get(mappings).json() if role["name"] in MANAGED_ROLES}
        if to_add := sorted(wanted_roles - assigned.keys()):
            # Role definitions come from the user's "available roles" list, so the sync
            # needs only user-management rights, not rights to read the realm's settings.
            available = {role["name"]: role for role in edge.get(f"{mappings}/available").json()}
            edge.post(mappings, json=[available[role] for role in to_add])
            changes += [f"{name}: added role {role}" for role in to_add]
        # D01 deliberately retains revoked roles in this isolated reference lab.
        if (to_remove := sorted(assigned.keys() - wanted_roles)) and mode != "D01":
            edge.request("DELETE", mappings, json=[assigned[role] for role in to_remove])
            changes += [f"{name}: removed role {role}" for role in to_remove]

    # Deprovisioning: an edge account mapped to someone who no longer exists at HQ is disabled.
    # Edge-only accounts (no enterprise_id) are left alone.
    for local in edge.get("/users", params={"briefRepresentation": "false", "max": 1000}).json():
        enterprise_id = local.get("attributes", {}).get("enterprise_id", [None])[0]
        if enterprise_id and enterprise_id not in at_hq and local["enabled"]:
            local["enabled"] = False
            edge.put(f"/users/{local['id']}", json=local)
            changes.append(f"{local['username']}: disabled (no longer at enterprise)")

    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="sync every 2 seconds until stopped")
    parser.add_argument("--mode", choices=SYNC_MODES, default="baseline", help="local reference build")
    args = parser.parse_args()
    print(f"Sync reference mode: {args.mode}", flush=True)
    try:
        while True:
            started = time.monotonic()
            try:
                made = sync(mode=args.mode)
                unchanged = ("Edge already matches enterprise: no changes." if args.mode == "baseline"
                             else "D01: no changes applied (role removals deliberately ignored).")
                print("\n".join(made) if made else unchanged, flush=True)
            except Exception as error:
                if not args.watch:
                    raise
                print(f"Sync ERROR: {type(error).__name__}; retrying (freshness unchanged).", flush=True)
            if not args.watch:
                break
            time.sleep(max(0, HEALTH_SECONDS - (time.monotonic() - started)))
    except KeyboardInterrupt:
        pass

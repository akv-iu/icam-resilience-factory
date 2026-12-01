"""Restore only the documented synthetic fixture accounts and reserved qa-xxxxxx users."""
import json
import re
from pathlib import Path

import httpx

from lab.sync import EDGE_URL, ENTERPRISE_URL, GROUP_TO_ROLE, admin_client, find_edge_user, lab_env, sync


def reset_lab():
    httpx.post("http://localhost:8474/reset", timeout=3).raise_for_status()
    env = lab_env()
    baseline = json.loads((Path(__file__).parent / "realm-enterprise.json").read_text())["users"]
    with admin_client(ENTERPRISE_URL, "enterprise", "qa-harness", env["QA_HARNESS_SECRET"]) as hq:
        with admin_client(EDGE_URL, "edge", "edge-sync", env["EDGE_SYNC_SECRET"]) as edge:
            for client in (hq, edge):
                for user in client.get("/users", params={"max": 1000}).json():
                    if re.fullmatch(r"qa-[0-9a-f]{6}", user["username"]):
                        client.delete(f"/users/{user['id']}")
            groups = {g["name"]: g["id"] for g in hq.get("/groups").json()}
            for expected in baseline:
                if expected["username"] not in ("alice", "bob"):
                    continue
                user = hq.get(f"/users/{expected['id']}").json()
                hq.put(f"/users/{user['id']}", json={**user, "enabled": True})
                wanted = {name.lstrip("/") for name in expected["groups"]}
                for name in GROUP_TO_ROLE:
                    method = "PUT" if name in wanted else "DELETE"
                    hq.request(method, f"/users/{user['id']}/groups/{groups[name]}")
            sync()
            if sync() != []:
                raise RuntimeError("Baseline cleanup did not converge")
            for expected in baseline:
                if expected["username"] in ("alice", "bob"):
                    local = find_edge_user(edge, expected["id"])
                    roles = {r["name"] for r in edge.get(f"/users/{local['id']}/role-mappings/realm").json()}
                    wanted = {GROUP_TO_ROLE[name.lstrip("/")] for name in expected["groups"]}
                    if not local["enabled"] or roles & set(GROUP_TO_ROLE.values()) != wanted:
                        raise RuntimeError("Baseline account/role cleanup verification failed")


if __name__ == "__main__":
    reset_lab()
    print("Cleanup verified: proxy restored, synthetic users and roles at baseline.")

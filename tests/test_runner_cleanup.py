"""Restore actual partial fixture changes, including a test user left by an interrupted run."""
import secrets

from lab.reset import reset_lab
from lab.sync import find_edge_user, sync


def test_reset_restores_partial_synthetic_changes(hq, edge_admin):
    alice = "e0000000-0000-4000-8000-00000000a11c"
    bob = "e0000000-0000-4000-8000-000000000b0b"
    group = next(g["id"] for g in hq.get("/groups").json() if g["name"] == "mission-admins")
    username = f"qa-{secrets.token_hex(3)}"
    try:
        user = hq.get(f"/users/{alice}").json()
        hq.put(f"/users/{alice}", json={**user, "enabled": False})
        hq.delete(f"/users/{bob}/groups/{group}")
        response = hq.post("/users", json={"username": username, "enabled": True})
        leftover = response.headers["location"].rsplit("/", 1)[-1]
        sync()
        assert find_edge_user(edge_admin, alice)["enabled"] is False
        reset_lab()
        assert hq.get(f"/users/{alice}").json()["enabled"] is True
        assert find_edge_user(edge_admin, alice)["enabled"] is True
        roles = edge_admin.get(f"/users/{find_edge_user(edge_admin, bob)['id']}/role-mappings/realm").json()
        assert "admin" in {r["name"] for r in roles}
        assert hq.get("/users", params={"username": username, "exact": True}).json() == []
        assert find_edge_user(edge_admin, leftover) is None
        assert sync() == []
    finally:
        reset_lab()

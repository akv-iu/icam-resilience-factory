"""Milestone 1 integration tests (T01-T03) against the real EDGE Keycloak.

The API runs in-process (Flask test client), but it checks real Keycloak-signed
tokens against Keycloak's real published keys (JWKS) and asks the edge Keycloak
for the user's current state. Shared login code is in conftest.py.

If Keycloak isn't running, these tests ERROR. They never skip or pass.
Start the lab first: `docker compose up -d`.
"""
import base64
import json

import pytest

# Fixed edge user IDs from lab/realm-edge.json. These are the expected answers
# ("test oracle") for "correct subject", known before the test runs.
ALICE_ID = "a11ce000-0000-4000-8000-000000000001"
BOB_ID = "b0b00000-0000-4000-8000-000000000002"


@pytest.fixture(scope="module")
def alice(login):
    return login("alice")


@pytest.fixture(scope="module")
def bob(login):
    return login("bob")


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_t01_user_logs_in_and_reaches_protected_api(api, alice):
    assert alice["token_type"] == "Bearer"
    response = api.get("/api/me", headers=bearer(alice["access_token"]))
    assert response.status_code == 200, response.json
    assert response.json["sub"] == ALICE_ID
    assert response.json["username"] == "alice"
    assert "user" in response.json["roles"]
    assert "admin" not in response.json["roles"]


def test_t02_user_gets_403_on_admin_resource(api, alice):
    response = api.get("/api/admin", headers=bearer(alice["access_token"]))
    assert response.status_code == 403
    assert response.json == {"error": "insufficient_role", "required_role": "admin"}


def test_t02_admin_reaches_admin_resource(api, bob):
    """Positive control: proves the 403 above comes from the role check, not a broken endpoint."""
    response = api.get("/api/admin", headers=bearer(bob["access_token"]))
    assert response.status_code == 200, response.json
    assert response.json["sub"] == BOB_ID


def give_myself_admin(access_token):
    """Edit the token's contents to add 'admin', keeping Keycloak's original signature."""
    header, payload, signature = access_token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["realm_access"]["roles"].append("admin")
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{header}.{forged}.{signature}"


T03_REAL_CASES = [
        ("missing token", "/api/me", lambda a: {}, "missing_bearer_token"),
        ("ID token used as access token", "/api/me", lambda a: bearer(a["id_token"]), "InvalidAudienceError"),
        ("token edited to add admin", "/api/admin", lambda a: bearer(give_myself_admin(a["access_token"])), "InvalidSignatureError"),
]


@pytest.mark.parametrize("case, path, make_headers, expected_reason", T03_REAL_CASES, ids=[case[0] for case in T03_REAL_CASES])
def test_t03_real_unacceptable_token_gets_401(api, alice, case, path, make_headers, expected_reason):
    response = api.get(path, headers=make_headers(alice))
    assert response.status_code == 401, case
    assert response.json == {"error": "invalid_token", "reason": expected_reason}, case

"""Fast checks of the API's token rules (T02, T03) and live-record rules (M2). No Keycloak needed.

Here the test plays a fake identity provider: it makes a throwaway RSA key,
signs tokens with it, and gives the API the matching public key. It also fakes
the edge Keycloak's answer to "what is this user's state right now?".
Each T03 case starts from a valid token and breaks exactly ONE thing, so a 401
can only be caused by that one thing. The test also checks the API's stated
reason, so a "reject everything" bug can't pass these tests by accident.
"""
import time
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from api.app import AUDIENCE, ISSUER, create_app
from lab.policy import access_error, record_sync

LAB_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
ATTACKER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeKeycloakKeys:
    """Stands in for Keycloak's JWKS endpoint: always hands out the lab public key."""

    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=LAB_KEY.public_key())


def make_token(key=LAB_KEY, alg="RS256", **changes):
    """A valid lab access token, with `changes` applied. A change of None removes that claim."""
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": "test-user-1",
        "preferred_username": "tester",
        "iat": now,
        "exp": now + 60,
        "realm_access": {"roles": ["user"]},
    }
    claims.update(changes)
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm=alg)


@pytest.fixture
def edge_record():
    """What the edge Keycloak says about the user RIGHT NOW. Tests change it."""
    return {"current_roles": ["user", "admin"], "inactive": False, "unreachable": False}


@pytest.fixture
def api(edge_record, tmp_path):
    def fake_live_check(token):
        if edge_record["unreachable"]:
            raise httpx.ConnectError("edge Keycloak unreachable")
        return None if edge_record["inactive"] else {"current_roles": edge_record["current_roles"]}

    state_file = tmp_path / "sync-state.json"
    record_sync(True, path=state_file)
    return create_app(jwks_client=FakeKeycloakKeys(), live_check=fake_live_check,
                      policy_check=lambda role: access_error(role, path=state_file)).test_client()


def call(api, path, token=None, header=None):
    if header is None and token is not None:
        header = f"Bearer {token}"
    return api.get(path, headers={"Authorization": header} if header else {})


def test_valid_token_is_accepted(api):
    """Positive control: without this, every 'rejected' test below could pass on a broken API."""
    response = call(api, "/api/me", make_token())
    assert response.status_code == 200
    assert response.json["sub"] == "test-user-1"
    assert response.json["roles"] == ["user"]


T03_CASES = [
        ("missing token", None, "missing_bearer_token"),
        ("wrong auth scheme", "Basic dGVzdDp0ZXN0", "missing_bearer_token"),
        ("not a JWT at all", "Bearer not-a-jwt", "DecodeError"),
        ("expired 1 second ago", lambda: make_token(exp=int(time.time()) - 1), "ExpiredSignatureError"),
        ("wrong audience", lambda: make_token(aud="some-other-api"), "InvalidAudienceError"),
        ("wrong issuer", lambda: make_token(iss="http://evil.example/realms/icam"), "InvalidIssuerError"),
        ("signed by an unknown key", lambda: make_token(key=ATTACKER_KEY), "InvalidSignatureError"),
        ("alg=none (unsigned)", lambda: make_token(key=None, alg="none"), "InvalidAlgorithmError"),
        ("alg=HS256 (shared secret)", lambda: make_token(key="x" * 32, alg="HS256"), "InvalidAlgorithmError"),
        ("no expiry claim", lambda: make_token(exp=None), "MissingRequiredClaimError"),
        ("no subject claim", lambda: make_token(sub=None), "MissingRequiredClaimError"),
]


@pytest.mark.parametrize("case, token_or_header, expected_reason", T03_CASES, ids=[case[0] for case in T03_CASES])
def test_t03_unacceptable_token_gets_401(api, case, token_or_header, expected_reason):
    if callable(token_or_header):
        response = call(api, "/api/me", token=token_or_header())
    else:
        response = call(api, "/api/me", header=token_or_header)
    assert response.status_code == 401, case
    assert response.json == {"error": "invalid_token", "reason": expected_reason}, case
    assert response.headers["WWW-Authenticate"].startswith("Bearer")


def test_t02_user_role_gets_403_on_admin(api):
    response = call(api, "/api/admin", make_token())
    assert response.status_code == 403
    assert response.json == {"error": "insufficient_role", "required_role": "admin"}


def test_t02_token_without_roles_gets_403_on_admin(api):
    """Fail closed: a missing roles claim means 'no roles', not 'skip the check'."""
    response = call(api, "/api/admin", make_token(realm_access=None))
    assert response.status_code == 403


def test_t02_admin_role_gets_admin_resource(api):
    """Positive control for the 403 tests above."""
    response = call(api, "/api/admin", make_token(realm_access={"roles": ["user", "admin"]}))
    assert response.status_code == 200
    assert response.json["sub"] == "test-user-1"


# --- Milestone 2: the token is a snapshot; the edge's current record has the final say ---

def test_role_removed_at_edge_beats_old_token(api, edge_record):
    edge_record["current_roles"] = ["user"]  # admin was revoked after the token was issued
    response = call(api, "/api/admin", make_token(realm_access={"roles": ["user", "admin"]}))
    assert response.status_code == 403


def test_role_only_on_edge_is_not_granted_until_new_token(api, edge_record):
    """Policy: a role counts only if the token AND the current record both have it."""
    response = call(api, "/api/admin", make_token())  # token: user only; edge record: user + admin
    assert response.status_code == 403


def test_inactive_user_gets_401(api, edge_record):
    edge_record["inactive"] = True  # disabled at the edge, or session ended
    response = call(api, "/api/me", make_token())
    assert response.status_code == 401
    assert response.json == {"error": "invalid_token", "reason": "inactive_user_or_session"}


def test_edge_unreachable_fails_closed(api, edge_record):
    edge_record["unreachable"] = True
    response = call(api, "/api/me", make_token())
    assert response.status_code == 503
    assert "sub" not in response.json

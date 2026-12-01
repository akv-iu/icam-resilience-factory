"""The edge's protected API (in OAuth terms, a "resource server").

It never sees passwords. It accepts a request only when the Bearer access token
is signed by the edge Keycloak realm, meant for this API, and not expired.
Then (Milestone 2) it asks the edge Keycloak about the user's state RIGHT NOW,
because a token is a snapshot from login time. A role counts only if the token
AND the current record both have it.
Bad, missing or no-longer-active credentials: 401. Good token but wrong role: 403.
"""
import os
import sys
from functools import wraps
from pathlib import Path

import httpx
import jwt
from flask import Flask, jsonify, request

# Preserve the original script entry point when importing the shared lab policy.
if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lab.policy import access_error

ISSUER = os.environ.get("ICAM_ISSUER", "http://localhost:8080/realms/edge")
AUDIENCE = os.environ.get("ICAM_AUDIENCE", "icam-api")
JWKS_URL = os.environ.get("ICAM_JWKS_URL", f"{ISSUER}/protocol/openid-connect/certs")
USERINFO_URL = os.environ.get("ICAM_USERINFO_URL", f"{ISSUER}/protocol/openid-connect/userinfo")


def edge_userinfo(token):
    """Ask the edge Keycloak (standard OIDC userinfo) about this user now.

    Returns the current claims, including `current_roles`, or None when the edge
    says the user is disabled or the login session has ended. No admin password needed.
    """
    response = httpx.get(USERINFO_URL, headers={"Authorization": f"Bearer {token}"}, timeout=5)
    if response.status_code == 401:
        return None
    response.raise_for_status()
    return response.json()


def create_app(jwks_client=None, live_check=edge_userinfo, policy_check=access_error):
    """Build the app. Tests pass fakes; normally it's the edge Keycloak's real JWKS and userinfo."""
    app = Flask(__name__)
    # Downloads Keycloak's public keys and caches them for 5 minutes. An unknown key ID
    # triggers one re-download; if the key still isn't there, the token is rejected.
    keys = jwks_client or jwt.PyJWKClient(JWKS_URL, cache_keys=True, lifespan=300, timeout=5)

    def reject(reason):
        response = jsonify(error="invalid_token", reason=reason)
        response.status_code = 401
        response.headers["WWW-Authenticate"] = 'Bearer error="invalid_token"'
        return response

    def check_token(token):
        """Return the token's verified claims, or raise jwt.PyJWTError."""
        signing_key = keys.get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],  # only Keycloak's algorithm; blocks "none" and HS256 tricks
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )

    def require_token(role=None):
        def decorator(view):
            @wraps(view)
            def wrapper():
                header = request.headers.get("Authorization", "")
                if not header.startswith("Bearer "):
                    return reject("missing_bearer_token")
                token = header.removeprefix("Bearer ")
                try:
                    claims = check_token(token)
                    current = live_check(token)  # only reached when the token itself is valid
                except (jwt.PyJWKClientConnectionError, httpx.HTTPError):
                    # Fail closed, but be honest that this is infrastructure, not the user's token.
                    return jsonify(error="cannot_reach_identity_provider"), 503
                except jwt.PyJWTError as error:
                    # Reason = the library's error type, e.g. InvalidAudienceError. It holds no
                    # token contents; it's here so the lab and its tests can show WHY.
                    return reject(type(error).__name__)
                if current is None:
                    return reject("inactive_user_or_session")
                token_roles = claims.get("realm_access", {}).get("roles", [])
                roles = [r for r in token_roles if r in current.get("current_roles", [])]
                if role and role not in roles:
                    return jsonify(error="insufficient_role", required_role=role), 403
                if denied := policy_check(role):
                    reason, status = denied
                    return jsonify(error="sync_policy_denied", reason=reason), status
                return view(claims, roles)

            return wrapper

        return decorator

    @app.get("/")
    def login_page():
        return app.send_static_file("index.html")

    @app.get("/api/me")
    @require_token()
    def me(claims, roles):
        return jsonify(sub=claims["sub"], username=claims.get("preferred_username"), roles=roles)

    @app.get("/api/admin")
    @require_token(role="admin")
    def admin(claims, roles):
        return jsonify(message="Admin area: you hold the admin role.", sub=claims["sub"])

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000)

# Build and learning log

Record only actual results. Do not fill with hypothetical results.

Roadmap v2 (owner decision 2026-11-30): four milestones; see SPEC.md "Scope".

| Milestone | Status | Evidence |
|---|---|---|
| Planning | Complete | Research, spec, lab policy and test plan drafted |
| 1 Identity fundamentals | Complete (owner approved 2026-11-30; Codex review and hands-on exercise skipped by owner choice) | 21/21 tests passed 2026-11-30 (entry below) |
| 2 Enterprise → edge sync | Implemented; awaiting owner approval | 29/29 tests passed 2026-11-30 (entry below) |
| 3 DDIL outage + revocation + D01 | Not started | — |
| 4 Results page, gate, demo | Not started | — |

## Milestone 1 entry
- **Date / milestone / commit:** 2026-11-30 / M1 / not committed yet (owner to review the diff, then commit).
- **What changed and why:**
  - One Keycloak (realm `icam`) in Docker Compose. Owner decision 2026-11-30: k3d/Helm deferred to keep M1 light.
  - Users alice (`user`) and bob (`user` + `admin`) with fixed IDs. Public client `icam-web` with PKCE S256 required, password grant off, and an audience mapper adding `icam-api`. 60 s access tokens. The issuer is pinned with `KC_HOSTNAME`.
  - Flask API (`api/app.py`): `/api/me` needs a valid token; `/api/admin` also needs the `admin` role. PyJWT checks the signature (RS256 only), issuer, audience, expiry and required claims against cached JWKS keys.
  - Test bench page (`api/static/index.html`, keycloak-js) runs T01–T03 in the browser and shows expected vs actual. The owner asked for the QA work to be prominent.
- **Versions and environment:**
  - Platform: Windows 11, Docker 28.5.1 (Linux engine).
  - Lab and libraries: Keycloak 26.8.2 (`quay.io/keycloak/keycloak:26.8.2`, `start-dev`), Python 3.14.8, Flask 3.1.3, PyJWT 2.15.1, cryptography 50.0.2, httpx 0.28.1, pytest 9.2.0, keycloak-js 26.2.5 (jsDelivr).
- **Commands run:** `docker compose up -d`; `.venv\Scripts\python.exe -m pytest -v`; `.venv\Scripts\python.exe api\app.py` plus a browser check in Chrome; `docker compose down`.
- **Actual output / evidence:**
  - Clean start: `21 passed in 43.46s` (6 Keycloak integration tests and 15 fast token tests).
  - Lab down: `15 passed, 6 errors in 96.31s`. Each error was `RuntimeError: Keycloak not reachable ... after 90 s`.
  - API with Keycloak unreachable and a key ID not in its cache: HTTP 503 `cannot_reach_identity_provider`.
  - Browser as alice: T01 200, T02 403, T03 401 (InvalidSignatureError), all PASS.
  - Browser as bob: T01 200, T02 200, T03 401, all PASS.
  - Real token claims observed: `iss=http://localhost:8080/realms/icam`, `aud=icam-api`, `sub` = fixed user ID, `exp-iat=60`, header `alg=RS256`. The ID token had `aud=icam-web` and `typ=ID`.
  - Teardown: `docker compose down` left no icam containers.
- **Failures and unexpected behavior:**
  1. The first automated login returned HTTP 400. The Keycloak log showed `error="cookie_not_found"`: Keycloak sets `Secure` cookies, browsers send them to http://localhost, and Python's cookie jar did not. Fixed in the test helper only.
  2. Without the audience mapper, every real token got 401 `MissingRequiredClaimError`. The access token had no `aud` claim at all; the prediction was `aud=account`, which was wrong. Adding the mapper fixed it.
  3. Mutation check: removing the API's issuer check made exactly one test fail (wrong issuer: 1 failed, 14 passed). The check was then restored.
- **Not tested / limits:**
  - Expiry of a real Keycloak token (needs a 60 s+ wait). Expiry is tested only with a local key.
  - The browser's automatic token refresh after 60 s was not observed.
  - The automated login depends on Keycloak 26.8.2's login form markup.
  - The Keycloak tests run the API in-process. Only the browser check exercised the real server.
  - Browser console: no errors recorded, but tracking started after the page loaded.
- **AI review findings and resolution:** Codex review not run (skipped by owner, 2026-11-30).
- **My mental model in my own words:** (owner to write)
- **Checkpoint answers / gaps:** The owner asked for the answers instead of attempting them; Claude provided them on 2026-11-30, plus three follow-up questions (unanswered).
- **Next milestone explicitly approved?** Yes (owner, 2026-11-30: "move ahead ... do milestone 2"; read as approval of roadmap v2).

## Milestone 2 entry
- **Date / milestone / commit:** 2026-11-30 / M2 / not committed yet (M1 and M2 changes are both uncommitted in the working tree).
- **What changed and why:**
  - Compose runs two Keycloaks: `enterprise` (8081, authoritative) and `edge` (8080). The M1 realm was renamed `icam` → `edge`.
  - The enterprise realm has groups `field-operators` and `mission-admins`, and service accounts `edge-sync` (view-users) and `qa-harness` (view+manage users, used by the tests).
  - The edge realm declares an `enterprise_id` user-profile attribute, has an `edge-sync` service account (view+manage users), and adds a userinfo-only `current_roles` mapper on `icam-web`.
  - `lab/sync.py` provisions, enables or disables, maps groups to roles, and deprovisions. It never copies passwords.
  - The API now calls edge userinfo after validating the token. Effective roles are the token's roles that the current record also has. A disabled user or ended session gets 401 `inactive_user_or_session`; an unreachable edge gets 503.
  - The bench shows "Roles in your token" next to "Roles on the edge now".
  - Shared login code moved to `tests/conftest.py`.
- **Versions and environment:** Same as M1, plus a second `quay.io/keycloak/keycloak:26.8.2` container. No new Python dependencies (httpx is now also used by the API and sync).
- **Commands run:** `docker compose up -d`; `.venv\Scripts\python.exe lab\sync.py`; `.venv\Scripts\python.exe -m pytest -v`; `.venv\Scripts\python.exe api\app.py` plus a browser check in Chrome; `docker compose down`.
- **Actual output / evidence:**
  - Clean start: `29 passed in 41.48s` (6 M1 integration, 4 M2 sync, 19 fast). That time includes about 35 s of Keycloak startup; with the lab already up, `29 passed in 5.27s`.
  - The sync on a fresh lab, and again after the tests: `Edge already matches enterprise: no changes.`
  - Browser as bob, baseline: token roles `admin, user`, edge now `admin, user`, T01/T02/T03 PASS.
  - After removing bob from `mission-admins` at HQ, the sync printed `bob: removed role admin`. Then: token roles still `admin, user`, edge now `user`, token 35 s from expiry, T02 actual 403 → FAIL against baseline.
  - Restoring bob, the sync printed `bob: added role admin`, then `no changes` on a second run.
  - Mutation check: making the API trust token roles alone failed exactly `test_role_removed_at_edge_beats_old_token` and `test_role_revoked_at_hq_stops_existing_edge_token` (2 failed, 18 passed). The code was then restored.
- **Failures and unexpected behavior:**
  1. Keycloak's admin API answered every service-account call with 401. Debug log: `Failed to verify identity token: Expected audience not available in the token`. Per Keycloak's upgrade notes, the Admin REST API now requires the token to carry the realm's admin-API audience and the built-in `kc-admin-api` scope. Fixed by adding `kc-admin-api` to the three service-account clients' default scopes.
  2. Reading role definitions (`/roles/{name}`) returned 403 for the sync. Rather than grant realm-read rights, the sync takes role definitions from the user's `role-mappings/realm/available` list.
  3. The first full run took 160 s. Measured cause: `localhost` took 2.14 s per new connection against 0.03 s for `127.0.0.1`, because Windows tries IPv6 `::1` first and Docker listened only on IPv4. Fixed by also binding `[::1]` (still loopback only). The run then took 5.27 s.
  4. Experiments showed that Keycloak's admin API ignores a client-supplied user ID and drops undeclared attributes. That is why `enterprise_id` is declared in the edge user profile and edge IDs differ from HQ IDs.
- **Not tested / limits:**
  - No outage yet (Milestone 3).
  - The sync is one-shot and not atomic across people.
  - The full-page user scan reads at most 1000 users.
  - Username/name changes at HQ are not copied after creation.
  - The "enterprise down, edge up" behavior was not exercised.
  - The lab-down ERROR behavior was verified only in M1; M2 uses the same bounded-wait fixtures.
- **AI review findings and resolution:** Codex review not run (owner choice).
- **My mental model in my own words:** (owner to write)
- **Checkpoint answers / gaps:** (owner to write)
- **Next milestone explicitly approved?** No

## Entry template
- Date / milestone / commit:
- What I changed and why:
- Versions and environment:
- Commands I ran:
- Actual output / evidence path (sanitized):
- Failure or unexpected behavior and explanation:
- AI review findings and resolution:
- My mental model in my own words:
- Checkpoint answers / gaps:
- Next milestone explicitly approved? No / Yes

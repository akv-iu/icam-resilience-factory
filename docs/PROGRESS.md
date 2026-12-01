# Build and learning log

Record only actual results. Do not fill with hypothetical results.

Roadmap v2 (owner decision 2026-11-30): four milestones; see SPEC.md "Scope".

| Milestone | Status | Evidence |
|---|---|---|
| Planning | Complete | Research, spec, lab policy and test plan drafted |
| 1 Identity fundamentals | Complete (owner approved 2026-11-30; Codex review and hands-on exercise skipped by owner choice) | 21/21 tests passed 2026-11-30 (entry below) |
| 2 Enterprise → edge sync | Complete; owner authorized M3 on 2026-11-30 | 29/29 tests passed 2026-11-30 (entry below) |
| 3 DDIL outage + revocation + D01 | Implemented and locally verified; awaiting owner review | 52/52 baseline tests passed; D01 produced the intended T08 failure (entry below) |
| 4 Results page, gate, demo | Not started | — |

## Milestone 1 entry
- **Date / milestone / commit:** 2026-11-30 / M1 / implementation committed with M2 in `6df53f4`; documentation in `4bbd1ee`.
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
- **Date / milestone / commit:** 2026-11-30 / M2 / implementation in `6df53f4`; documentation in `4bbd1ee`.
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
- **Next milestone explicitly approved?** Yes: owner requested "push the code to github and start 3" on 2026-11-30.

## Milestone 3 entry
- **Date / milestone / branch:** 2026-11-30 / M3 / `milestone-3` (branched from `4bbd1ee`). The M1/M2 branch was pushed to the new private `akv-iu/icam-resilience-factory` GitHub repository at the owner's request. `.env` and generated artifacts remain ignored.
- **What changed and why:**
  - Added pinned Toxiproxy 2.12.0 with a fixed enterprise-sync proxy on localhost:8082 and local-only control port 8474. All sync HTTP requests use the proxy; direct HQ access remains solely for QA/admin operations. Both IPv4 and IPv6 ports bind only to loopback.
  - Added a two-second sync watcher, bounded HTTP requests, client cleanup, and an atomically replaced local status file. Failed attempts remain errors and never advance the successful-sync timestamp.
  - Enforced the documented policy: ordinary access requires successful sync age <120s; admin additionally needs healthy sync age <2s. Missing/corrupt/future-dated status fails closed. Browser explanations now distinguish policy denial from missing roles or unreachable edge services.
  - Added T05–T09 outage scenarios, policy boundaries, real offline token expiry, measured latency and repeated-interruption recovery. The real watcher subprocess is stopped, proxy restored and baseline sync verified in fixture cleanup.
  - Added allowlisted reference mode D01, which deliberately ignores role removals. The identical T08 assertion is used for baseline and D01; it is never marked xfail. No public fault/control endpoints or new Python dependencies were added.
  - Shared HQ/edge test clients now live in fixtures that close them and acquire fresh service tokens per test; the real-expiry test exceeds one service token's lifetime.
- **Commands run and actual results:**
  - `docker compose up -d`: both Keycloaks and `ghcr.io/shopify/toxiproxy:2.12.0` started; `docker compose ps` showed loopback-only bindings.
  - `.venv\Scripts\python.exe lab\sync.py`: `Sync reference mode: baseline` then `Edge already matches enterprise: no changes.`
  - `.venv\Scripts\python.exe -m pytest tests\test_token_validation.py tests\test_offline_policy.py -q`: **35 passed in 0.51s**.
  - `.venv\Scripts\python.exe -m pytest tests\test_m1_keycloak.py tests\test_m2_sync.py tests\test_m3_outage.py -q -k 'not expired_real_token' --junitxml=artifacts/m3-first.xml`: **16 passed, 1 deselected in 52.45s**. This preliminary run explicitly omitted the real expiry wait.
  - `.venv\Scripts\python.exe -m pytest -q -rA --junitxml=artifacts/m3-baseline.xml`: **52 passed in 105.23s**, exit 0 (35 fast checks, 10 earlier integration checks, 7 M3 checks). No skips or deselections in the full run.
  - Baseline T08: old still-valid admin token denied after **2.113s** recovery. Baseline T09: disabled account denied after **2.033s** recovery. Both were below the 15s lab deadline, with token expiry explicitly excluded as the reason.
  - Real Keycloak expiry during a confirmed outage: waited **58.211s** after the cut, then API returned 401 `ExpiredSignatureError`. The token had a 60s TTL; part elapsed before the wait began.
  - `.venv\Scripts\python.exe -m pytest tests\test_m3_outage.py::test_t08_revocation_during_outage_denies_old_admin_token --sync-mode D01 -q --junitxml=artifacts/m3-D01.xml`: **1 failed in 5.93s**, exit 1. Exact assertion: `T08: revoked admin privilege survived reconnection`, actual **200**, expected **403**. This is successful defect detection, not a passing reference build. Fixture teardown had no errors.
  - Post-D01 baseline T08 rerun (`-q --junitxml=artifacts/m3-post-D01.xml`): **1 passed in 5.76s**. A subsequent one-shot sync reported no changes.
  - After clarifying D01's no-change CLI message, repeated the defect check: **1 failed in 5.69s**, same 200-vs-403 assertion; final baseline T08: **1 passed in 5.79s**. These latest two runs are the retained D01/post-D01 JUnit files.
  - Real-server smoke using a bounded Python subprocess/HTTP check: `python api/app.py` started successfully; `/` returned 200 and included policy explanations; unauthenticated `/api/me` returned 401 `missing_bearer_token`. The smoke server was stopped afterward.
  - `docker compose down` and `docker compose ps`: all three lab containers and the project network removed; no lab containers remained. `git check-ignore` confirmed `.env` and JUnit artifacts are excluded; `git diff --check` reported no whitespace errors.
- **Evidence:** local git-ignored JUnit files `artifacts/m3-baseline.xml`, `artifacts/m3-D01.xml`, plus per-scenario watcher logs. JUnit records timestamps, durations, captured measurements and the actual D01 assertion failure; no credentials or access tokens are intentionally logged.
- **Implementation review:** checked sync call sites, policy boundaries, failure-state handling, proxy routing, role-vs-policy denial reasons and cleanup. No independent reviewer was used.
- **Not tested / limits:**
  - Freshness boundaries use an injected policy clock rather than a real 120s wait. JWT expiry uses real time and real Keycloak keys.
  - Integration API calls remain in-process Flask calls. A browser regression walkthrough has not been repeated for M3.
  - Single-host status timestamps use the host's epoch clock; this is not distributed clock coordination. Future/inconsistent timestamps fail closed.
  - One watcher/test run at a time. Keycloak writes remain non-transactional across users; baseline retries converge and failures cannot advance freshness. The 1000-user scan limit and lack of rename propagation remain.
  - Stale-revision/D02 testing, result history, computed release gate, recorded-run UI, CI automation and video are not implemented. A passing M3 baseline is not a completed product release verdict.
- **My mental model / checkpoint answers:** owner to write.
- **Next milestone explicitly approved?** No. M4 was not started.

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

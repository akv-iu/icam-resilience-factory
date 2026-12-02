# Build and learning log

Record only actual results. Do not fill with hypothetical results.

Roadmap v2 (owner decision 2026-11-30): four milestones; see SPEC.md "Scope".

| Milestone | Status | Evidence |
|---|---|---|
| Planning | Complete | Research, spec, lab policy and test plan drafted |
| 1 Identity fundamentals | Complete (approved 2026-11-30) | 21/21 tests passed 2026-11-30 (entry below) |
| 2 Enterprise → edge sync | Complete; owner authorized M3 on 2026-11-30 | 29/29 tests passed 2026-11-30 (entry below) |
| 3 DDIL outage + revocation + D01 | Complete; owner confirmed understanding and authorized M4 | 52/52 baseline tests passed; D01 produced the intended T08 failure (entry below) |
| 4 Results page, gate, demo | Implemented and locally verified; browser visual QA and owner checkpoint remain | Real READY/BLOCKED pair, lab-down INCONCLUSIVE attempt and 90-second captioned evidence video (entry below) |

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
- **AI review findings and resolution:** Independent AI review not run for this milestone.
- **My mental model in my own words:** (owner to write)
- **Checkpoint answers / gaps:** Concepts reviewed in a guided walkthrough (2026-11-30).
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
- **AI review findings and resolution:** Independent AI review not run for this milestone.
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
- **Next milestone explicitly approved?** Yes: after reading the M3 study notes, the owner explicitly requested M4 without waiting for written answers.

## Milestone 4 entry
- **Date / branch / implementation:** 2026-11-30 (owner's America/Denver date) / `milestone-4` / implementation commit `c192650`. The owner confirmed understanding of M3 and authorized M4 without waiting for checkpoint answers. The gate concepts and plan were explained before implementation; the M4 lesson/checkpoint is now in LEARNING.md.
- **What changed and why:**
  - Added a Flask-served release console at `/console`, retaining `/` for the OIDC identity bench. Fixed baseline/D01 runs expose real progress, outcomes, scenario/requirement mapping, expected/actual observations, saved run history and sanitized JSON downloads. Matching comparisons require identical source, policy and suite.
  - Added a fixed release-v1 contract (52 M1–M3 cases), a pytest phase/evidence reporter and a computed gate. Missing/skipped cases cannot pass. Setup/teardown/collection errors, timeout, malformed evidence, changed source or unverified cleanup are INCONCLUSIVE; required assertion failure is BLOCKED; only an eligible complete all-pass run is READY.
  - Used standard-library SQLite and a separate Python worker, without new packages. A unique active slot rejects overlapping API/CLI jobs. Pytest has a 240s timeout; owned process-tree termination precedes cleanup. The reset restores only documented synthetic users/groups and reserved `qa-xxxxxx` fixtures. Hard-abandoned runs retain their lock and require explicit local recovery after recorded workers stop.
  - Protected console routes with loopback/Host checks and same-origin JSON mutations. Public inputs accept only baseline/D01, never targets, commands, paths or proxy controls. Configured secrets/JWTs are redacted before evidence persistence.
  - Added UTC event times, measured elapsed duration, revision/dirty state, source/policy fingerprints, Python/platform metadata and reproduction commands. Source is fingerprinted at both ends of a run.
  - Added a two-minute review guide and a 90-second captioned video generator using saved matching real runs. The artifact is an explicitly labeled evidence walkthrough with an SRT transcript, not a browser screen recording. The first render clipped lower caption lines; frame inspection caught it, fixed-position line rendering corrected it, and frames were inspected again.
- **Commands and observed results:**
  - `python -m pytest tests/test_release_console.py tests/test_runner_cleanup.py tests/test_token_validation.py tests/test_offline_policy.py -q`: **64 passed in 3.66s**. This includes the actual partial-reset integration test, which disabled Alice, removed Bob's admin role and left a QA fixture, then verified baseline restoration and fixture deletion.
  - Final no-lab subset before the video layout correction (`test_release_console.py`, `test_token_validation.py`, `test_offline_policy.py`): **63 passed in 1.85s**. `python -m pytest --collect-only -q`: **81 tests collected**. The console's mandatory contract remains 52; control tests are outside it to avoid recursive runs.
  - Flask HTTP/asset smoke: `/console`, its CSS/JS, empty initial history and JSON routes responded as expected. Static checks verified referenced DOM IDs and unique IDs; `node --check api/static/console.js` passed. No browser interaction pass is claimed.
  - Initial backend baseline run `e1b391cf4f5b4a63b8587414eb65035b`: **READY, 52 passed, cleanup verified, 106.183s**.
  - Matching source pair on commit `c192650`, clean working tree at launch, source fingerprint `9c23cdab293c6d6915c353e8d6f240d14956e717b6bedbca4900a1747fae4c1f`:
    - Baseline `bfc0e23155ac431bba9718fee34ee980`: **READY, 52 passed, 0 failed/errors/skips; cleanup verified; 103.354s**. T08: actual 403 `insufficient_role`, recovery **2.086s**, old token still unexpired.
    - D01 `50306f52732f4cd58f79ec0eb652c01f`: **BLOCKED, 51 passed, 1 failed, 0 errors/skips; cleanup verified; 104.081s**. T08: actual **200**, expected **403**, recovery **1.945s**, old token still unexpired. Source fingerprints at start/end agreed on both runs.
  - A real second POST while the matching baseline was active returned **409**. A controlled owned Python parent/child process self-check exercised Windows process-tree stopping; both terminated. No lab or unrelated process was targeted by that check.
  - After `docker compose down`, a real CLI invocation `python -m lab.runs --mode baseline` produced run `283c81ed77cd4490811c3e14da03d694`: **INCONCLUSIVE**, zero executed checks, cleanup unverified, **9.205s**, exit **1**. No lab containers remained. The earlier completed READY/BLOCKED downloads remained readable with their original counts and recorded labels.
  - Export scans of the actual complete baseline/D01 JSON found no configured password/secret values or JWT-shaped text.
  - `python -m lab.demo_video bfc0e23155ac431bba9718fee34ee980 50306f52732f4cd58f79ec0eb652c01f`: generated MP4, captions and source-run metadata. FFprobe verified **90.000000 seconds, 1280×720**; intro, revocation and D01 frames were inspected after the caption correction.
  - A subsequent CLI baseline on `bdaeb54`, run `501406f15efb4738b61e44a4cf77b000`, stopped with **30 passed and incomplete evidence**, pytest exit 1, cleanup verified, **110.946s**. It correctly remained **INCONCLUSIVE**. That implementation discarded subprocess stderr, so the exact original exception was not retained.
  - Diagnostic reproduction found a Windows concurrent-reader/atomic-replace race: **281 PermissionErrors in 300 publications** using the original writer under continuous reads. Unified evidence/status publication behind one writer with bounded PermissionError retries; all other errors still raise. Added real held-reader and retry-exhaustion regressions, plus sanitized subprocess diagnostics.
  - After that fix: **66 passed in 4.26s**, then **66 passed in 3.97s** across the control/token/policy/reset selection. The same continuous-reader stress completed **100 publications with 0 PermissionErrors**. Final collection: **83 tests** (52 mandatory release cases plus 31 runner/gate/reset/video controls; the 66-case control selection includes 35 shared fast release checks).
  - **Final fixed-source CLI pair**, commit `1e2e9ea06e810ca1ff54c55d323d6a463a2ebc57`, clean working tree at both launches. Both start/end source fingerprints were `27c244cfcaab767502f4d82d4387605eb107eb4b690545a2f8cb7a58f72d24a7`; policy fingerprint `b436cc50abf11425bb9ba523708c300b62d96069bfdc9c202fa7860bf5e3e8d8`:
    - `.venv\Scripts\python.exe -m lab.runs --mode baseline`: run `ebe77998706c442a9b03ca16fc8aa610`, **READY, 52 passed, no failures/errors/skips, cleanup verified, 104.063s, exit 0**. T08 actual **403**, `insufficient_role`, recovery **2.071s**, old token unexpired.
    - `.venv\Scripts\python.exe -m lab.runs --mode D01`: run `b16550a8b7d642a2bfcffad75652a7d1`, **BLOCKED, 51 passed, 1 intended T08 failure, no errors/skips, cleanup verified, 103.244s, exit 1**. T08 actual **200**, expected **403**, recovery **1.968s**, old token unexpired.
    - Regenerated the video with `python -m lab.demo_video ebe77998706c442a9b03ca16fc8aa610 b16550a8b7d642a2bfcffad75652a7d1`. FFprobe: **90.000000s, 1280×720**. Inspected a frame from each of all six segments; captions fit. Final video SHA-256: `92b9a517543815533eac5daf089b01427f87cdfeaa51f9fe29b2eab82dd3adc5`.
    - Stopped Docker again; final recorded baseline/D01 downloads retained their correct verdicts and counts. Export scans again found no configured secrets or JWT-shaped text. The final exports and `artifacts/m4-pair.json` now point to this fixed-source pair.
- **Evidence:** local `artifacts/runs/runs.sqlite`, each run's sanitized `evidence.json`, `artifacts/baseline-export.json`, `artifacts/D01-export.json`, and `artifacts/demo/{milestone-4.mp4,captions.srt,demo.json}`. These are generated, git-ignored artifacts; `.env` remains ignored. See DEMO.md to reproduce.
- **Review / limits:** implementation was checked against the contract, trust boundaries, error/gate behavior, stable-source comparison and cleanup, with focused controls. No independent reviewer was used. Browser access reported its host unavailable; native browser fallback then stopped because the tool could not verify the current Windows browser URL sufficiently to enforce policy. UI input stopped, and visual/interactivity/accessibility behavior in a real browser remains unverified. The video is captioned recorded evidence with no narration. Distributed queues, automatic worker-crash recovery, D02/revision ordering, Kubernetes and public hosting remain optional/unimplemented.
- **Owner exercise / checkpoint:** follow DEMO.md, run from the UI/CLI, compare JSON counts and explain the T08 failure in your own words. Answers remain for the owner.
- **Further milestones approved?** No optional extras were started.

## Milestone 5A — frontend browser suite (2026-12-02, branch milestone-5-frontend)
- **What changed:** Playwright 1.65.3 + pytest-playwright 0.10.0 (Chromium headless shell 159). 20 browser checks: `tests/test_frontend_bench.py` (14, real Keycloak login, real API, real sync heartbeat; screen compared with the API response captured from browser traffic) and `tests/test_frontend_console.py` (6: 2 real, 4 labeled MOCKED via `page.route`). The bench under test runs on localhost:5001 (`bench_server` fixture; its run store cannot start runs); port 5001 added to the edge realm. Seeded faults F01–F03 in `lab/frontend_faults.py`, applied server-side by `create_app(frontend_mode=...)`; no mode name reaches the page. `record_step` takes an optional `page` and saves a real screenshot. keycloak-js 26.2.5 vendored to `api/static/vendor/` (was jsdelivr). Backend authorization unchanged.
- **Results (real runs, `pytest tests/test_frontend_bench.py tests/test_frontend_console.py --frontend-mode MODE`):** baseline 20/20 passed (20.8s). F01: fe05 failed (screen "Allowed" while API returned 403 `insufficient_role`). F02: fe07 failed (revoked admin still under "Roles on the edge now"; API 403) and fe11 failed (same stale cache shows `user` after the session ended). F03: fe08 failed (old 200 stayed on screen after the browser went offline). Full repository run: **104 passed in 121.17s**.
- **Real defects found (not seeded):**
  1. Console: a failed start (409) message was overwritten by the next poll within 1.5s. fe18 failed, then passed after a minimal `console.js` fix (`startError` kept until the next successful start).
  2. Backend, **open, owner decision pending:** the API intermittently rejects fresh genuine Keycloak tokens with 401 `ImmatureSignatureError` (token `iat` slightly ahead of the API host clock; PyJWT allows zero skew). Observed in fe04/fe06/fe08/fe10/fe11 across several full runs, including twice on baseline; not reproduced when tests ran alone. A bounded 5s iat allowance with strict expiry was proposed but not applied (backend change requires owner approval). Until resolved, frontend pass/fail results can be flaky.
- **Not done in 5A:** visual regression baselines (Python Playwright has no built-in screenshot comparison; screenshots are evidence only); token-renewal timing test; factory/console integration (5B).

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

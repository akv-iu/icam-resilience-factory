# ICAM Resilience Factory

A reusable QA harness for release validation of distributed identity systems under controlled network disruption. Independent reference lab, not a Tactical ID product or assessment of its software.

**Status:** Milestones 1–4 are implemented on roadmap v2 (see `docs/SPEC.md`). The Flask release console is at `/console`; actual results and verification limits are in `docs/PROGRESS.md`. Browser visual QA and the owner's hands-on checkpoint remain.

## Release console (Milestone 4)
With the existing virtual environment and `.env`, start Docker Desktop, then:
```powershell
docker compose up -d
.venv\Scripts\python.exe -m lab.reset  # retry after Keycloak startup if it is still booting
.venv\Scripts\python.exe api\app.py
```
Open http://localhost:5000/console. Run **baseline**, then **D01**, using the same fixed release-v1 suite. Stop manual sync watchers before starting a release job. The runner resets the documented synthetic accounts and reserved QA fixtures and admits one active job across UI and CLI callers.

The console shows real per-case outcomes, expected/actual observations, cleanup, run history, source/policy fingerprints and sanitized JSON downloads. Completed results are labeled **Recorded real run** and remain readable when Docker is stopped. A run that cannot prepare or clean up the lab is INCONCLUSIVE. A passing subset, skipped check or empty report cannot become READY. D01 must remain BLOCKED when T08 catches retained admin access.

The fixed release-v1 contract contains 52 mandatory M1–M3 checks. The broader repository tests also verify the gate, runner, redaction, local access boundary and fixture reset. These controls are outside the lab release suite so it cannot recursively launch itself.

CLI equivalents (D01 should exit 1):
```powershell
.venv\Scripts\python.exe -m lab.runs --mode baseline
.venv\Scripts\python.exe -m lab.runs --mode D01
```
Run history and evidence live under git-ignored `artifacts/runs/`. The 90-second captioned video and its transcript are generated from a matching pair of real runs; see `docs/DEMO.md` for the review flow, video command and abandoned-worker recovery. Console controls are local-only and accept no arbitrary targets or commands. No remote deployment is included.

## What the lab tests
Two independent Keycloaks: **enterprise** (headquarters, the source of truth) and **edge** (field base, where people log in). A sync copies who exists, who is enabled and who holds which role from enterprise to edge, never passwords. The edge API checks every token *and* the edge's current record of the person, because a token is a snapshot from login time.

| Test | Requirement | What it checks | Where |
|---|---|---|---|
| T01 | R01 | alice logs in at the edge (Authorization Code + PKCE); `/api/me` returns 200 with her fixed subject ID | `tests/test_m1_keycloak.py` |
| T02 | R01 | alice (user role) gets 403 on `/api/admin`; bob (admin) gets 200 as the positive control | both token test files |
| T03 | R01, R03 | Missing, expired, wrong-audience, wrong-issuer, forged-signature, `alg=none`/HS256, and ID-token-instead-of-access-token all get 401, each with its specific reason | both token test files |
| T04 | R02 | A new person at HQ is created at the edge exactly once; a second sync changes nothing; the mapped role is correct; no password is copied | `tests/test_m2_sync.py` |
| R02 | R02 | A person removed at HQ is disabled at the edge | `tests/test_m2_sync.py` |
| T05 | R03 | A new edge login works during a verified sync-link outage; a real Keycloak token is rejected when it expires offline | `tests/test_m3_outage.py` |
| T06 | R04 | During confirmed outage, admin access and unknown/disabled local logins are denied | `tests/test_m3_outage.py` |
| T07 | R04 | At the 120-second freshness boundary, a still-valid token loses protected access; a successful sync restores it | `tests/test_offline_policy.py`, `tests/test_m3_outage.py` |
| T08 | R05 | HQ revokes bob's admin, both online and during an outage → after sync/recovery, his *unexpired* old token is refused on `/api/admin` | `tests/test_m2_sync.py`, `tests/test_m3_outage.py` |
| T09 | R02, R05 | HQ disables alice, both online and during an outage → after sync/recovery, her old token gets 401 and a new login is refused | `tests/test_m2_sync.py`, `tests/test_m3_outage.py` |
| R06 subset | R06 | Measure 100 ms proxy latency and recover from two repeated interruptions; stale revisions are deferred | `tests/test_m3_outage.py` |
| T11 | R07, R09, R12 | Same fixed suite on baseline and D01; actual T08 failure computes BLOCKED; real evidence and cleanup are recorded | `lab/runs.py`, `tests/test_release_console.py` |

How the tests avoid false passes:
- Each negative test changes one thing and asserts the specific reason.
- Positive controls (bob gets 200) prove a 403 comes from the rule being tested.
- The revocation test first proves the old token still claims admin and hasn't expired.
- Every sync test restores the lab, and the module checks that edge and HQ match before *and* after.
- If a Keycloak is down, its tests report ERROR; they never pass or skip.

Run it (PowerShell, from this folder; needs only Docker Desktop and Python):
```powershell
Copy-Item .env.example .env                    # synthetic lab passwords and secrets; git-ignored
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
docker compose up -d                           # edge :8080, HQ :8081, sync proxy :8082 (localhost only)
.venv\Scripts\python.exe -m pytest -v          # includes a real 60-second token-expiry wait
.venv\Scripts\python.exe lab\sync.py           # sync enterprise -> edge and print what changed
.venv\Scripts\python.exe lab\sync.py --watch   # leave running; attempts sync every 2 seconds
# In another terminal:
.venv\Scripts\python.exe api\app.py            # test bench UI on http://localhost:5000
docker compose down                            # teardown: removes the containers and all lab data
```
Try the Milestone 2 story by hand:
1. Log in to the bench as bob.
2. At http://localhost:8081/admin (realm `enterprise`), remove bob from the `mission-admins` group.
3. Leave the baseline sync watcher running, then press "Run all". "Roles on the edge now" drops to `user`, and T02 turns 403 even though bob's token still says admin. Restore his group afterward.

Milestone 3 (stop any manually started watcher before running tests; the tests manage their own):
```powershell
# Fast policy and token checks; no containers required:
.venv\Scripts\python.exe -m pytest tests\test_token_validation.py tests\test_offline_policy.py -q
# Baseline, with local containers up:
.venv\Scripts\python.exe -m pytest -q -rA --junitxml=artifacts/m3-baseline.xml
# SAME T08 assertion, deliberately faulty reference sync; EXPECT exit 1, not a passing suite:
.venv\Scripts\python.exe -m pytest tests\test_m3_outage.py::test_t08_revocation_during_outage_denies_old_admin_token --sync-mode D01 -q --junitxml=artifacts/m3-D01.xml
```

The proxy controls at localhost:8474 are used only by the local tests. Every sync request goes through :8082; only QA/admin operations use HQ directly on :8081. There is no outage fallback to the direct URL. Tests restore the proxy, stop their watcher, and reconcile the lab even when D01 fails.

The watcher and API share `artifacts/sync-state.json` (git-ignored, no secrets). Ordinary access requires a successful sync less than 120 seconds ago. Admin access additionally requires a successful sync less than 2 seconds ago; a failed attempt closes admin access immediately. Missing/corrupt state returns 503; expired freshness returns 403. A single sync is enough for a quick check, but use `--watch` for the browser bench.

Known limits:
- The 120-second freshness boundary uses an injected policy clock; real JWT expiry is tested with a real wait. JWT validation is unchanged.
- The automated login reads Keycloak 26.8.2's login form.
- The Keycloak tests run the API in-process; the browser bench exercises the real server.
- Run one watcher or one test suite at a time. Sync writes are not atomic across people: a failed run raises, preserves the previous freshness timestamp, and converges on retry. Revision ordering is deferred.
- Freshness uses the host's UTC epoch clock across processes; timestamps in the future fail closed. This is a single-host lab, not a distributed clock protocol.
- The local control API can change proxy destinations. Its ports must stay bound to loopback; it is never a public app feature.
- Username/name changes at HQ are not copied after creation.

## Start here (Windows / VS Code)
1. Extract this folder and open it in VS Code (`code .` from the folder, or File > Open Folder).
2. Read `docs/SPEC.md`, `docs/TEST_PLAN.md`, and `docs/LEARNING.md` (Milestone 1).
3. In the integrated PowerShell terminal, check the prerequisites:
   ```powershell
   git --version
   docker version
   k3d version
   kubectl version --client
   helm version
   python --version
   node --version
   npm --version
   ```
   Start Docker Desktop in Linux-container mode; use WSL2 if appropriate. Install missing tools using official links in `docs/SETUP.md`. Do not install a second cluster if one already meets the needs.
4. Initialize Git: `git init -b main` then `git add .` then `git commit -m "docs: establish ICAM QA project scope"` (configure Git identity if required).
5. Open Claude Code in this workspace. Paste the first prompt in `docs/AI_WORKFLOW.md`. It is intentionally restricted to milestone 1.
6. Run the commands Claude provides yourself. Review the diff with Codex, do the hands-on exercise and answer the checkpoint before moving on.

## Documents
| File | Purpose |
|---|---|
| `docs/RESEARCH.md` | Public evidence and company alignment |
| `docs/SPEC.md` | Product scope and acceptance criteria |
| `docs/ARCHITECTURE.md` | Lab design, policy and execution flows |
| `docs/TEST_PLAN.md` | Risk-based requirements and test cases |
| `docs/LEARNING.md` | Build-to-learn curriculum and checkpoints |
| `docs/INTERVIEW_PREP.md` | Questions and evidence to prepare |
| `docs/AI_WORKFLOW.md` | Initial Claude and Codex prompts |
| `docs/SETUP.md` | Tool setup and version policy |
| `docs/PROGRESS.md` | Actual milestone evidence and learning log |
| `CLAUDE.md`, `AGENTS.md` | Persistent AI guardrails |

## Definition of a useful demo
A viewer opens the release console, runs a predefined lab scenario, sees actual network and identity events, and compares a passing baseline against a deliberately faulty reference build. The release gate is computed from test evidence, not decorative UI data.

Use only your own isolated lab. Never connect to Tactical ID or a third-party service without explicit permission. Public demos use synthetic users and curated sandbox scenarios only.

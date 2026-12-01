# ICAM Resilience Factory

A reusable QA harness for release validation of distributed identity systems under controlled network disruption. Independent reference lab, not a Tactical ID product or assessment of its software.

**Status:** Milestones 1 (identity basics) and 2 (enterprise → edge sync) are implemented, on roadmap v2 (see `docs/SPEC.md`). Milestone 3 (network outage) is not started. Actual run evidence is in `docs/PROGRESS.md`.

## What the lab tests
Two independent Keycloaks: **enterprise** (headquarters, the source of truth) and **edge** (field base, where people log in). A sync copies who exists, who is enabled and who holds which role from enterprise to edge, never passwords. The edge API checks every token *and* the edge's current record of the person, because a token is a snapshot from login time.

| Test | Requirement | What it checks | Where |
|---|---|---|---|
| T01 | R01 | alice logs in at the edge (Authorization Code + PKCE); `/api/me` returns 200 with her fixed subject ID | `tests/test_m1_keycloak.py` |
| T02 | R01 | alice (user role) gets 403 on `/api/admin`; bob (admin) gets 200 as the positive control | both token test files |
| T03 | R01, R03 | Missing, expired, wrong-audience, wrong-issuer, forged-signature, `alg=none`/HS256, and ID-token-instead-of-access-token all get 401, each with its specific reason | both token test files |
| T04 | R02 | A new person at HQ is created at the edge exactly once; a second sync changes nothing; the mapped role is correct; no password is copied | `tests/test_m2_sync.py` |
| R02 | R02 | A person removed at HQ is disabled at the edge | `tests/test_m2_sync.py` |
| T08 (no outage yet) | R05 | HQ revokes bob's admin → after sync, his *unexpired* old token is refused on `/api/admin` | `tests/test_m2_sync.py` |
| T09 (no outage yet) | R02, R05 | HQ disables alice → after sync, her old token gets 401 and a new login is refused | `tests/test_m2_sync.py` |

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
docker compose up -d                           # edge on :8080, enterprise on :8081 (this computer only)
.venv\Scripts\python.exe -m pytest -v          # fast tests only: add tests\test_token_validation.py
.venv\Scripts\python.exe lab\sync.py           # sync enterprise -> edge and print what changed
.venv\Scripts\python.exe api\app.py            # test bench UI on http://localhost:5000 (log in as alice or bob)
docker compose down                            # teardown: removes the containers and all lab data
```
Try the Milestone 2 story by hand:
1. Log in to the bench as bob.
2. At http://localhost:8081/admin (realm `enterprise`), remove bob from the `mission-admins` group.
3. Run the sync, then press "Run all". "Roles on the edge now" drops to `user`, and T02 turns 403 even though bob's token still says admin.

Known limits:
- Expiry is tested only with a local signing key, not a real Keycloak token (that would need a 60 s+ wait).
- The automated login reads Keycloak 26.8.2's login form.
- The Keycloak tests run the API in-process; the browser bench exercises the real server.
- The sync is one-shot (no schedule yet) and not atomic across people: a failed run raises and is fixed by re-running.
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

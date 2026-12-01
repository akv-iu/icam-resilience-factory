# Risk-based test plan

Status (2026-11-30):
- **Implemented:** T01–T04, T05–T09 including verified outages, and a bounded latency/repeated-interruption subset of R06. M2's no-outage T08/T09 controls remain.
- **T11 implemented in M4:** the fixed release-v1 suite runs on baseline and D01, records sanitized phase/step evidence, verifies cleanup and computes READY/BLOCKED/INCONCLUSIVE/NOT READY. A D01 run must FAIL, not xfail or pass. M3's JUnit reproduction commands remain available.
- **Timing:** freshness thresholds use an injected policy clock without altering JWT validation. Real Keycloak token expiry is also tested with a real wait during an outage.
- **Optional under roadmap v2:** D02, T10 and T12.
- **Evidence:** docs/PROGRESS.md.

Requirements map to SPEC.md; expected behavior refers to the explicit lab policy in ARCHITECTURE.md. Use only synthetic identities and controlled local services. Baseline test outcomes are not known until execution.

## Core scenarios
| ID / req | Priority | Setup and action | Expected assertion |
|---|---|---|---|
| T01 / R01 | Critical | Enrolled ordinary user logs in via OIDC; request protected API | Valid access token; 200 and correct subject |
| T02 / R01 | Critical | Ordinary user requests admin-only resource | 403; no protected payload |
| T03 / R01,R03 | Critical | Missing, expired, invalid-signature or wrong-audience token (parameterized) | 401; no protected payload |
| T04 / R02 | High | Provision synthetic user/group, map identity and sync twice | One stable subject, correct mapped group; no duplicates |
| T05 / R03,R04 | Critical | Confirm healthy baseline, cut sync proxy, establish NEW local login before freshness deadline | Login via edge succeeds; ordinary resource allowed; upstream unreachable independently verified |
| T06 / R04 | Critical | Known offline state; privileged request, unknown or disabled local user | Privileged action denied; unknown/disabled users cannot access |
| T07 / R04 | Critical | Advance policy clock past freshness bound; valid local token | Protected access denied until successful sync (test threshold boundaries separately) |
| T08 / R05 | Critical | Revoke admin privilege centrally during outage; reconnect and observe | Within 15s of verified reconnect, edge state reflects revocation; old still-valid edge token denied admin (mint fresh pre-apply token as needed to isolate revocation from expiry) |
| T09 / R02,R05 | Critical | Deactivate enterprise user during outage; reconnect | Edge deactivated within deadline; existing valid token denied; new login denied |
| T10 / R06 | High | Introduce latency and repeated proxy interruptions; replay duplicate and stale revision | No stale revision overwrites committed state; retry bounded; freshness not advanced by failed sync |
| T11 / R07,R09,R12 | Critical | Run same critical tests on clean vs intentionally faulty sync mode | Baseline meets policy; fault produces expected failing assertion and BLOCKED gate; sanitized evidence present |
| T12 / R08,R09,R10,R11 | High | Interrupt worker or make lab unavailable; inspect run and reset | ERROR/not-ready rather than pass; cleanup/timeout; console and CI accurately report status |

## Seeded defects (reference lab only)
- D01: deliberately ignore a role removal during sync. T08 must catch stale privilege after reconnect.
- D02: deliberately allow stale revision to overwrite committed state. T10 must detect state regression.
Implement as isolated fault modes, with baseline default and clear UI label. Do not weaken token validation or expose any real credentials. If a fault is not detected, report it as a harness gap, not a successful demo. Each mode gets identical input data and policy.

## Execution and evidence
Use Pytest fixtures to seed/reset users and group membership; bounded polling rather than arbitrary sleeps; proxy restore in finally; verify network interruption by probe; capture UTC timestamps, elapsed time, build/config revision, requirement ID, expected/actual, redacted HTTP status/body snippets, before/after identity state and cleanup status. Keep access tokens, secrets and personal data out of logs. Parameterize meaningful boundaries. Test setup failures should be distinct from product behavior failures.

Gate = READY only when all required cases executed and passed, cleanup verified, no critical assertion failures or harness errors. Missing/skipped mandatory cases = NOT READY. FAIL assertion = BLOCKED. ERROR infrastructure = INCONCLUSIVE (not shippable). Exact statuses and counts reflect real execution.

M4's mandatory release-v1 contract is in `lab/catalog.py` (52 M1–M3 cases). Gate/runner/redaction/video controls live in `tests/test_release_console.py` and the real partial-reset integration check in `tests/test_runner_cleanup.py`; these controls are outside the invoked suite to avoid recursive runs. Setup/teardown errors, interrupted or mismatched collection, malformed outcomes, source changes, missing/skipped checks and failed cleanup cannot become READY. Timeout controls verify the error decision and cleanup attempt; the owned Windows process-tree stop mechanism also has a recorded self-check. The UI accepts only fixed localhost scenarios, checks same-origin writes and rejects a concurrent run.

Browser visual/interactivity QA must be reported separately from Flask HTTP/asset checks. The environment's browser policy stopped M4 computer use, so no browser pass is claimed. The owner's UI-vs-CLI learning checkpoint and independent code review remain human follow-up work.

## Additional tests if time permits
OIDC login via Playwright; token issuer/key rotation; duplicate task submission; edge pod restart and persisted sync state; rollout readiness; audit event survival; UI empty/error states; SCIM PATCH contract and group membership removal. Explicitly mark unsupported scenarios. Do not claim full compliance or complete coverage.

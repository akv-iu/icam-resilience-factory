# Product specification

## Objective
A release validation console and reusable test harness that demonstrate actual identity and authorization behavior in a reproducible DDIL lab. Optimize for a two-minute review and an explainable implementation, not scale or feature count.

## Users and workflow
A QA engineer selects a baseline or seeded-fault reference build and a predefined scenario suite. A queued run starts in an isolated sandbox, prepares synthetic users, changes network conditions, executes assertions, restores the environment, and records a release decision with evidence. The UI exposes run history and detailed failure steps. A viewer can inspect an explicitly labeled recorded real run even when the live lab is unavailable.

## MVP requirements
| ID | Requirement |
|---|---|
| R01 | Real OIDC login, token validation and authorization on protected API |
| R02 | Provision, change and deactivate synthetic identities; validate role and state mapping |
| R03 | Test new local login and token expiry when enterprise sync link is interrupted |
| R04 | Enforce explicit bounded offline access policy and fail closed for unknown identities |
| R05 | Reconcile identity changes on reconnection within the lab deadline; do not resurrect revoked privileges |
| R06 | Recover from temporary network degradation and repeated sync attempts |
| R07 | Real test assertions produce expected/actual, sanitized evidence and reproducible run metadata |
| R08 | Background runs have explicit terminal states, safe cleanup and bounded concurrency |
| R09 | Release gate blocks security-critical failures and never treats errors/skips as passes |
| R10 | Console displays runs and a guided two-minute baseline-versus-defect demonstration |
| R11 | Kubernetes/Helm deployment and repeatable CI regression command |
| R12 | Prove detection with at least two deliberately seeded defects in our reference system |

## Scope
**Roadmap v2 (owner decision 2026-11-30):** four milestones: (1) identity basics, (2) enterprise + edge with a simple sync, (3) Toxiproxy outage + revocation tests + seeded defect D01, (4) results page with baseline vs faulty build, release gate, evidence and video. Optional if time allows: SCIM, revision numbers/D02/T10, Celery/RabbitMQ/Postgres run queue (R08 and T12), Next.js, k3d/Helm (R11), public live demo. Where this section conflicts with older text below, roadmap v2 wins.

**Milestone 5 — frontend QA factory (owner decision 2026-12-02).** A separate frontend-v1 suite runs in a real browser, with its own verdict, next to the unchanged backend release-v1 suite (52 checks). Lean scope: about 15–20 meaningful browser checks, not a count target. Seeded frontend faults F01–F03 are served by the app; backend authorization is unchanged. Each step carries a real screenshot in the existing step timeline. The console gets two tabs, Backend and Frontend. AI exploration findings become tiles in the Frontend tab and never decide the gate.
- 5A: Playwright suite plus F01 (UI shows success on a 403), F02 (a revoked role still shown as current) and F03 (a network failure leaves the old result on screen), with real command-line runs.
- 5B: screenshots in evidence, Backend/Frontend tabs, and frontend runs through the factory.
- 5C: a Claude Code exploration skill with Playwright MCP, a blind exploration session, and a finding lifecycle (candidate → confirmed or rejected → regression test).
- 5D: demo video and docs/FRONTEND_LEARNING.md.

One enterprise Keycloak, one edge Keycloak, simple metadata sync service and one protected API. Separate credentials enrolled independently in both lab realms; no password replication. Real user/group SCIM API if validated; explicit group-to-role mapping, separate sync adapter as needed. A stable baseline and two faulty reference modes only; use fixed allowlisted modes and never weaken a public production service. No arbitrary URLs, external scanning, custom cryptography, production IdP, multi-tenancy, LLM test judge, service mesh or Kubernetes operator. LDAP, SAML, Vault/PKI, extra providers are deferred.

## Demo interface
- Overview: selected build, network profile, test counts, run status, gate decision; start button with visible in-progress state.
- Scenario detail: requirement ID, purpose, time-ordered steps, expected vs actual, redacted evidence, reproduction command.
- History: compare same suite and policy on baseline and faulty versions; label measured run time and build revision.
- Empty/error states and recorded-run labels; no fake results. Polling suffices. Accessible controls, readable layout and concise explanations.

## Shipping criteria (targets, not current results)
12 core cases in TEST_PLAN pass on baseline when eligible; seeded defects are actually detected; outage and recovery evidenced; cleanup verified; one Helm chart for lab/app configuration; real results visible; 90-second video; instructions reproducible by a second person. Target 20–30 meaningful cases only if time permits. Record actual coverage and measurements. No need to hit an arbitrary count.

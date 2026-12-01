# Architecture and lab contract

**Roadmap v2 (owner decision 2026-11-30), as built through Milestone 3:** Docker Compose runs two independent Keycloaks: `enterprise` (port 8081, authoritative) and `edge` (port 8080, where people log in), plus Toxiproxy for controlled sync-link disruption. Published ports bind to this computer only. `lab/sync.py` copies people, enabled status and group→role mappings using least-privilege service accounts. Accounts are matched by `enterprise_id`; passwords are never copied. The edge API validates tokens and current local user state, then enforces sync freshness. It holds no admin credentials. Celery/RabbitMQ/Postgres and k3d/Helm below are optional extras, not MVP.

## Milestone 3 implementation
Sync uses `localhost:8082` through the fixed Toxiproxy `enterprise-sync` proxy to `enterprise:8080`. The QA harness retains direct localhost:8081 access to change HQ identities while that link is cut; the sync never falls back to it. The edge IdP and Flask API remain local and reachable. All published ports, including proxy controls on :8474, bind only to IPv4/IPv6 loopback. Configuration follows the [pinned Toxiproxy documentation](https://github.com/Shopify/toxiproxy/blob/v2.12.0/README.md).

`lab/sync.py --watch` attempts a sync every 2 seconds, with bounded HTTP timeouts. Only a fully completed attempt atomically replaces the shared `artifacts/sync-state.json` with a new success timestamp. Failure records unhealthy status without advancing freshness; the watcher prints the error type and retries. One-shot mode still raises and exits nonzero. No tokens, credentials or user records enter the state file. The API has no sync credentials or proxy controls.

The API denies ordinary protected access at age >=120 seconds and admin access unless health is true and the last successful sync is <2 seconds old. Thus a stopped or hung watcher also loses admin eligibility. Missing, malformed, future-dated or inconsistent timestamps fail closed with 503; policy denials use 403 with an explicit reason. Identity/signature checks and current local roles are still required. Persisted timestamps use the single host's UTC epoch clock; retry scheduling and recovery measurements use monotonic time. Policy-clock injection exists only in Python test construction, never in a public endpoint.

`baseline` is the default sync mode. The only alternate mode, explicitly labeled `D01` in CLI output, deliberately ignores role removals. The same T08 test must fail on that mode and restore the lab afterward. Results-page build labeling and a computed release gate belong to Milestone 4.

M3 is a serial, single-host lab: it does not make the multi-person Keycloak writes atomic. Partial changes can remain after an error, but the attempt cannot advance freshness, admin access is closed, and a baseline retry converges. Revision ordering/D02 and transactional snapshot commits remain deferred under roadmap v2.

## Milestone 4 implementation
The Flask-served console is `/console`; `/` remains the existing OIDC identity bench. The console API provides `POST /api/runs`, `GET /api/runs`, `GET /api/runs/{id}` and an evidence download at `GET /api/runs/{id}/evidence`. It accepts only the fixed baseline/D01 mode and release-v1 suite. Loopback client/Host checks protect every console route; writes also require the console header, JSON body and a same-origin browser request. No arbitrary command, URL, path, admin credential or proxy control is accepted from the UI.

Standard-library SQLite stores run metadata in `artifacts/runs/runs.sqlite`; a unique partial index permits one active run across API/CLI processes. A separate Python worker prepares the documented synthetic baseline, invokes the fixed pytest files, waits with a 240-second timeout and restores/verifies the lab. Normal timeout handling stops the owned pytest process tree before resetting. Hard worker death retains the slot, becomes INCONCLUSIVE after its deadline and requires explicit local recovery after recorded workers stop. Distributed queues and automatic crash recovery remain optional.

The saved release-v1 contract names each mandatory test function and its parameter count. Pytest's [public reporting hooks](https://docs.pytest.org/en/stable/reference/reference.html#pytest.hookspec.pytest_runtest_logreport) record collection and setup/call/teardown outcomes. Setup, teardown and collection failures are errors, not assertion failures. Sanitization removes configured passwords/secrets, JWTs and bearer credentials before any evidence JSON is written. T08 includes the verified outage, HQ group change, actual HTTP response, old-token roles/validity, recovery duration and fixture cleanup observations. Other checks expose real phase outcomes and their declared expected behavior.

The gate is computed from those outcomes, the saved mandatory contract, pytest's exit code and cleanup. Errors/incomplete execution or unverified cleanup are INCONCLUSIVE; required assertion failures are BLOCKED; missing/skipped or unexpected cases are NOT READY; only a complete all-pass matching suite with verified cleanup is READY. Progress has no READY decision. Source fingerprints are checked before and after execution; a change prevents a READY/BLOCKED claim about a stable build. Metadata includes UTC timestamps, monotonic duration, git revision/dirty state, source/policy digests, Python version and reproduction command.

Completed runs remain explicit recorded real executions when the live lab is stopped. Comparison requires identical source fingerprint, policy fingerprint and suite; displayed counts come from persisted outcomes. The captioned video generator reads a matching READY baseline and BLOCKED D01, verifies the actual T08 observations and renders a 90-second evidence walkthrough plus SRT transcript. It is labeled as recorded evidence and is not a browser screen recording.

Evidence and sync status share one atomic JSON writer. Windows can deny a rename while a reader holds the old file; publication retries that specific error at most ten times with a total backoff of 0.45 seconds, then raises. Failed publication is never ignored. Pytest stdout/stderr is drained in memory, sanitized and capped before it is stored; interrupted reports retain diagnostics without writing raw token/credential logs.

## Logical topology (original plan, optional components shown)
```mermaid
flowchart TD
  UI[Next.js console] --> API[Flask control API]
  API --> DB[(PostgreSQL run records)]
  API --> MQ[RabbitMQ]
  MQ --> W[Celery worker / Pytest]
  W --> DB
  W --> E[Enterprise Keycloak]
  W --> P[Toxiproxy control - private]
  W --> L[Edge Keycloak / protected Flask API]
  S[Edge sync process] --> P
  P --> E
  S --> L
```
A single k3d cluster initially, with enterprise, edge and QA namespaces. Namespace separation alone is not a network partition. All edge-to-enterprise sync traffic must use the proxy; verify there is no bypass. Use a network policy only with a verified enforcing CNI. Edge login and protected API remain reachable locally during enterprise disruption. Deployment topology is a reference lab, not a replica of TIP.

## Identity design
- Enterprise authoritative for subject identifiers, enabled status and lab groups/roles. Edge uses stable mapped subject identifiers; never correlate on mutable email alone.
- Use independent edge Keycloak with independently enrolled synthetic credentials. Metadata changes flow through a small versioned snapshot or event adapter; do not sync passwords, signing keys or session tokens. SCIM manages users/groups; map groups to roles explicitly. For the earliest milestone use one IdP and its documented APIs, then add the second.
- OIDC Authorization Code + PKCE for interactive login. For automated login use a documented browser flow (Playwright when needed); client credentials for machine-only setup/admin operations with least privilege. No password grant in app. API validates signature, allowed algorithm, issuer, audience, expiry and authorization; use JWKS with a bounded cache and fail closed on unknown keys. Never treat ID tokens as API access tokens.
- Edge protected API checks current locally committed enabled state and privileges in addition to validating the token. Thus an existing token cannot retain a revoked role after local reconciliation. This is a lab policy, not a generic property of JWT or Keycloak. Existing token claims alone do not update when roles change.

## Explicit lab policy v1
Configurable demonstration thresholds, not industry standards or Tactical ID requirements:
- Freshness budget: 120 seconds since last successful authoritative sync; convergence deadline: 15 seconds after healthy reconnection, polling every 2 seconds. Token TTL: 60 seconds. Use monotonic elapsed time where applicable; injectable time for unit tests, real bounded waits for integration evidence.
- Before freshness expires, enrolled enabled users may establish local sessions and access ordinary protected resources with valid tokens and local role state. Privileged actions fail closed when sync link is known unhealthy or last successful check is too old (define health detection interval of 2 seconds; tests wait for confirmed offline status).
- After budget expires, protected resources deny access until authoritative sync succeeds. Never accept expired/tampered tokens, unknown users or explicitly disabled local users. A central revocation cannot be learned during a complete outage; document that limitation. After recovery, updated state must remove old privileges, including for previously minted tokens. Test exact thresholds in policy unit tests.
- Sync apply is idempotent and failures cannot advance freshness. M3 atomically publishes sync status only after all writes succeed; identity writes themselves are not transactional. Stale-revision rejection, revision storage and atomic snapshot commits are deferred extensions under roadmap v2.

## Run orchestration (original optional queue plan)
POST /api/runs accepts only fixed build and suite enums; GET /api/runs/{id} exposes status/results, GET /api/runs lists history. Persist run ID, build revision, policy version, timestamps and test outcomes. Statuses queued/running/passed/failed/error/canceled; distinguish product assertion failure from harness/infrastructure error. Celery task uses run ID as deduplication key, idempotent setup, timeout and finally cleanup; broker delivery is not exactly-once. Begin with one worker and one active lab run. If worker dies, bounded stale-run recovery resets sandbox and marks run error; do not report a pass. Do not expose broker, proxy or admin endpoints publicly.

## Deployment (optional extension)
One repo and one lab Helm chart. Container images pinned, namespaced services, readiness checks, persistent PostgreSQL data as needed; synthetic resettable realm configuration. Local k3d using Docker runtime; CI unit tests and an explicitly configured integration job. Public UI may show recorded genuine evidence or a constrained live demo with timeouts, rate limits and no user-supplied endpoints. No production-grade deployment claims.

## Suggested layout as implementation grows
```text
backend/      Flask API, Celery worker, persistence
qa/           pytest cases, provider adapters, fixtures, assertions
lab/          synthetic realm config, sync adapter, protected API
frontend/     Next.js release console
infra/helm/   lab and app chart
artifacts/    sanitized local test evidence (generated; ignored)
.github/      CI workflows
```
Prefer simple modules over unnecessary abstractions. A provider adapter interface is useful only where it separates configuration/protocol calls from assertions; implement one real adapter first.

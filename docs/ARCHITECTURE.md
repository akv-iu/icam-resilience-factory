# Architecture and lab contract

**Roadmap v2 (owner decision 2026-11-30), as built through Milestone 2:** Docker Compose runs two independent Keycloaks: `enterprise` (port 8081, authoritative) and `edge` (port 8080, where people log in), bound to this computer only. `lab/sync.py` copies people, enabled status and group→role mappings from enterprise to edge, using least-privilege service accounts. Edge accounts are matched by the `enterprise_id` attribute, and passwords are never copied. The edge API validates the token locally, then calls the edge's standard OIDC userinfo endpoint for the user's current state (`current_roles`, or 401 when disabled or the session has ended). It holds no admin credentials. Celery/RabbitMQ/Postgres and k3d/Helm below are optional extras, not MVP. Toxiproxy (Milestone 3) runs in Compose.

## Logical topology (original plan)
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
- Sync apply must be idempotent and reject stale revisions; atomic commit before reporting success. Failures cannot advance freshness. Store sync timestamps/revision and audit transitions without secrets.

## Run orchestration
POST /api/runs accepts only fixed build and suite enums; GET /api/runs/{id} exposes status/results, GET /api/runs lists history. Persist run ID, build revision, policy version, timestamps and test outcomes. Statuses queued/running/passed/failed/error/canceled; distinguish product assertion failure from harness/infrastructure error. Celery task uses run ID as deduplication key, idempotent setup, timeout and finally cleanup; broker delivery is not exactly-once. Begin with one worker and one active lab run. If worker dies, bounded stale-run recovery resets sandbox and marks run error; do not report a pass. Do not expose broker, proxy or admin endpoints publicly.

## Deployment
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

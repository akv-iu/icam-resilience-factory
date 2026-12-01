# Learning while building

For every milestone: prerequisites (plain English + technical) → implementation plan → AI build → independent code review → you run an experiment → explain observed outcome → checkpoint. Do not advance on a failing core test or material conceptual gap; do not block on harmless terminology slips. Spend most effort on explaining the execution flow and diagnosing failures, not memorizing syntax.

| Phase | Build | Concepts to master | Hands-on checkpoint |
|---|---|---|---|
| 1 | One Keycloak on k3d, protected API, initial tests | IdP, realm, client, subject, OAuth vs OIDC, access vs ID vs refresh token, issuer, audience, JWKS, roles, HTTP 401/403 | Log in with two roles; trace token validation; change token audience in controlled fixture; explain rejection |
| 2 | Separate edge realm, SCIM adapter, sync | Provisioning/deprovisioning, group-role mapping, authoritative source, identity mapping, atomic apply, revisions, idempotency | Provision and sync twice; change role; compare before/after and explain why password enrollment is separate |
| 3 | Helm lab and proxy-driven outages | Pods, services, DNS, namespace, CNI, readiness, persistent volume; DDIL, stale state, availability vs authorization | Cut enterprise sync link, prove edge local login works; restore link and inspect reconciliation |
| 4 | Test suites and fault modes | Risk-based QA, test oracle, positive/negative/boundary, fixtures, regression, defect severity, reproducibility | Run T08 against baseline and faulty mode; explain why the assertion is not accidentally passing due to expired token |
| 5 | Flask/Celery/RabbitMQ/Postgres | API lifecycle, task queues, acknowledgments, retries, deduplication, timeouts, transaction/state | Kill a worker during isolated run; observe error and cleanup; explain at-least-once delivery |
| 6 | Next.js dashboard, CI, demo | Release gate, test evidence, coverage limits, accessibility, CI/CD | Run same suite from UI and CLI; verify displayed counts match persisted results; narrate a defect in 90 seconds |

## Milestone 1 lesson (start here)
**Concepts to know first:** An identity provider verifies who a user is. A realm is a Keycloak boundary for users, clients and policy. A client is an application registered with the provider. OAuth delegates access; OIDC adds a standardized identity layer. An access token is meant for an API, an ID token for the client, a refresh token for obtaining new tokens from the issuer. JWKS exposes public keys for signature verification. RBAC assigns privileges through roles. Kubernetes runs services in pods; a Service gives stable discovery even when pods are replaced.

**Flow:** Browser redirects to IdP with Authorization Code + PKCE; user authenticates; browser/client exchanges code using verifier; API checks access token signature and claims, then checks privileges. Missing or unacceptable credentials usually yield 401; accepted credentials with insufficient permission yield 403. A JWT is a signed statement, not an always-current database record. Offline verification of a previously issued JWT is not the same as a new login while offline.

**Mental model:** IdP issues a signed pass; API verifies who issued it, whom it is for, whether it is still valid, and what the holder is allowed to do. The signature proves integrity, not current authorization in a disconnected system.

**Checkpoint questions (answer without AI):**
1. Why can't a valid ID token automatically authorize an API request?
2. Why verify issuer and audience even if the signature is valid?
3. What is the difference between 401 and 403 in our test cases?
4. Can an existing access token remain valid after an enterprise role changes? How do we handle this later?
5. Draw browser → Keycloak → protected API; explain which component performs each check.
6. Which actual test did you run, what failed first, and what evidence explained it?

Record your own explanation in PROGRESS.md. Ask the AI to challenge your reasoning, not supply answers before you attempt them.

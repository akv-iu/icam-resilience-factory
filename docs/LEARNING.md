# Learning while building

For every milestone: prerequisites (plain English + technical) → implementation plan → AI build → independent code review → you run an experiment → explain observed outcome → checkpoint. Do not advance on a failing core test or material conceptual gap; do not block on harmless terminology slips. Spend most effort on explaining the execution flow and diagnosing failures, not memorizing syntax.

| Phase | Build | Concepts to master | Hands-on checkpoint |
|---|---|---|---|
| 1 | One Keycloak in Docker Compose (owner decision 2026-11-30: k3d/Helm deferred), protected API, test bench page, initial tests | IdP, realm, client, subject, OAuth vs OIDC, access vs ID vs refresh token, issuer, audience, JWKS, roles, HTTP 401/403 | Log in with two roles; trace token validation; change token audience in controlled fixture; explain rejection |
| 2 | Enterprise + edge Keycloak (Compose), simple sync script, API live check via userinfo (roadmap v2) | Provisioning/deprovisioning, group-role mapping, authoritative source, identity mapping, idempotency, token snapshot vs current record, least-privilege service accounts | Provision and sync twice; change role; compare before/after and explain why password enrollment is separate |
| 3 | Toxiproxy in Compose, outages, revocation tests, seeded defect D01 | DDIL, stale state, availability vs authorization, freshness limit, test oracle, false positives, regression | Cut enterprise sync link, prove edge local login works; revoke during outage; restore link and inspect reconciliation; show D01 is caught |
| 4 | Results page (baseline vs faulty build), release gate, evidence, video | Release gate, test evidence, coverage limits, accessibility, reproducibility | Run the suite from the UI and CLI; verify displayed counts match real results; narrate a defect in 90 seconds |
| Optional | k3d/Helm, Celery/RabbitMQ/Postgres, Next.js, SCIM, CI | Pods/services, task queues, at-least-once delivery, CI/CD | Only if time allows after phase 4 |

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

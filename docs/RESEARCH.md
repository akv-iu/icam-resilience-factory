# Research: distributed identity QA

Reviewed 2026-11-30. Public evidence only. These are hypotheses for QA work, not verified internal pain points or defects. Do not claim access to TIP, an affiliation, or a confirmed vacancy.

## Evidence and implications
| Evidence | Inferred QA risk | Lab response |
|---|---|---|
| Tactical ID describes TIP management, directory and identity service mesh modules [1] | Policy, directory and application integration regressions | Provisioning, login and protected-resource assertions |
| Field exercise report describes enterprise-to-edge identity synchronization and three mission application integrations [1,2] | Divergent state and integration failure during changing deployments | Reconnect and reconciliation tests; real protected API |
| Release announcement describes Okta, Entra and IdentityHub integration and additional planned Keycloak/LDAP support [3] | Provider-specific behavior and contract drift | One real Keycloak adapter; explicit capability contract |
| Army enterprise ICAM description includes disconnected tactical operation [4] | Availability and policy correctness may conflict | Explicit offline policy and bounded recovery SLA |
| Lead engineer's public portfolio describes Flask/Python, Next.js/TypeScript, PostgreSQL, RabbitMQ/Celery and Kubernetes [5] | Asynchronous and deployment failure modes | Use same reported stack where practical, not a claim about all teams |

## Stack decision
Reported company alignment: Python/Flask, Next.js/TypeScript, PostgreSQL, RabbitMQ/Celery, containerized Kubernetes deployment. Helm is a sensible implementation choice, not independently confirmed here. Keycloak is a publicly announced integration direction, not proof of its internal IdP. k3d, Helm, HTTPX, Pytest, Playwright, Toxiproxy, GitHub Actions and shadcn/ui are our choices.

Keycloak 26.8 promotes SCIM to supported [6]; verify actual realm/client setup and user/group mapping against official docs before using it. SCIM provisioning is not a full synchronization engine and does not automatically transfer password verifiers, sessions or arbitrary role semantics. Offline refresh tokens still need a reachable Keycloak server [7]. Use a separate edge Keycloak for actual local login, with separately enrolled synthetic credentials; synchronize only explicitly supported identity metadata. Don't implement authentication cryptography yourself.

## Priorities
1. Identity lifecycle: authorized/unauthorized actions and deprovisioning.
2. DDIL: upstream failure with locally reachable IdP, latency, recovery.
3. Synchronization: stale metadata, monotonic revisions, retries, idempotency and bounded convergence.
4. Release quality: evidence, regression detection, false positives and infrastructure errors.
5. Secondary: deployment recovery, audit events, browser smoke tests. PKI, LDAP, SAML and Vault are future work, not MVP promises.

## Sources
1. Tactical ID company updates: https://www.linkedin.com/company/tactical-id-llc
2. PCC6 field report: https://www.linkedin.com/posts/michael-giles-7b6b9723_letsgongc2-ddil-icam-activity-7491313299578535936-Thjf
3. Tactical ID 2026.3 release: https://www.linkedin.com/posts/tactical-id-llc_identity-zerotrust-cybersecurity-activity-7440097236828672000-duvu
4. Army E-ICAM: https://cpec2in.army.mil/Organizations/PM-Interoperability-Integrations-and-Services/Enterprise-Identity-Credential-and-Access-Management/
5. Michael McClelland professional portfolio: https://www.michaeljamesmcclelland.com/
6. Keycloak 26.8.0 release: https://www.keycloak.org/2026/10/keycloak-2680-released ; upgrade guide: https://www.keycloak.org/docs/26.8.0/upgrading/
7. Keycloak server administration: https://www.keycloak.org/docs/latest/server_admin/
8. Toxiproxy: https://github.com/Shopify/toxiproxy
9. NIST Zero Trust Architecture: https://csrc.nist.gov/pubs/sp/800/207/final
10. SCIM protocols: https://www.rfc-editor.org/rfc/rfc7643 and https://www.rfc-editor.org/rfc/rfc7644
11. OAuth security BCP: https://www.rfc-editor.org/rfc/rfc9700

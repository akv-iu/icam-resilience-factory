# Interview preparation

Do not memorize answers or claim results that aren't measured. After each phase add a real example and point to its code/test/evidence.

| Question | Evidence to prepare |
|---|---|
| Why this project, and how is it relevant to Tactical ID? | Public sources, identity continuity vs security, independent lab distinction |
| What is ICAM? How is authentication different from authorization? | Phase 1 login flow and 401/403 case |
| What do OAuth, OIDC, SCIM and LDAP do differently? | Protocol responsibilities; SCIM isn't a password replication protocol; LDAP deferred |
| How can an edge authenticate without enterprise connectivity? | Locally reachable IdP and independently enrolled credentials |
| What happens when a user is revoked while offline? | Policy assumptions, freshness bound, recovery test; no magical immediate revocation |
| How do you know a test is correct? | Explicit oracle, expected/actual, negative case, fault detection |
| What makes the test reusable? | Config and adapter boundary; candidly state only one implemented provider until another exists |
| Why Kubernetes, Helm and Toxiproxy? | Deployment repeatability and controllable data path, not namespaces alone |
| How do retries and worker crashes affect results? | Run state, idempotency, error handling and cleanup |
| What if 100% of tests pass? | Coverage limitations, skipped cases, seeded defects, residual risk |
| What did AI generate, and what did you verify? | Design decisions, code review, commands, failure and correction |
| What would you need to test TIP itself? | Authorized environment, specs, deployment topology, policy requirements, test data and release gates |

## Two-minute narrative (fill after actual build)
Problem (20s) → independent reference lab and policy (20s) → baseline vs fault detection and evidence (60s) → limits and next QA questions (20s).

For a hiring conversation, ask about regression bottlenecks, realistic DDIL test environments, test data, provider coverage and release criteria. Do not ask for proprietary material before authorization.

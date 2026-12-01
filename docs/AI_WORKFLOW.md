# Claude Code + Codex workflow

## First Claude Code prompt (paste into VS Code)
```text
Read CLAUDE.md, AGENTS.md and all docs, especially SPEC, ARCHITECTURE, TEST_PLAN, LEARNING and PROGRESS. We are building ICAM Resilience Factory, a lean QA portfolio project for distributed identity systems. This is a build-to-learn workflow. Implement ONLY milestone 1 after presenting a short plan and teaching me its prerequisites. Start by checking my environment and showing commands I can run. Use k3d/Kubernetes and Helm from the start, one pinned Keycloak version (verify the image and docs), a minimal protected Flask API, and pytest/HTTPX tests for T01–T03. Use OIDC Authorization Code + PKCE for real user login and documented browser automation if needed; don't use ID tokens for API access or disable token validation. Configure explicit issuer, audience, roles, and synthetic test users. Use official libraries for verification. A small browser login flow is enough; do not implement the release dashboard yet. Make setup reproducible, include a teardown, and avoid secrets in tracked files. Do not add Celery, RabbitMQ, the second IdP, SCIM, sync, Toxiproxy, or other phases yet. If a dependency/version/configuration is uncertain, verify official docs and state what is untested.
Before coding, explain the end-to-end login flow and list the files you intend to create. After coding, run what you can and show exact commands, actual test output, limitations, and a short walkthrough of each important file. Update docs/PROGRESS.md only with actual evidence, then STOP. Give me the milestone 1 hands-on exercise and ask the checkpoint questions without answering them. Do not proceed to milestone 2 until I explicitly approve.
```

## First Codex review prompt
```text
Review the milestone 1 git diff against CLAUDE.md, AGENTS.md, docs/SPEC.md, docs/ARCHITECTURE.md and T01–T03 in docs/TEST_PLAN.md. Focus on correctness, security, actual test coverage, reproducibility, and scope. Check JWT issuer/audience/signature/expiry, correct use of OIDC access tokens, role assertions, real test setup and cleanup, secrets handling, and Kubernetes/Helm assumptions. Look for false-positive tests and unverified claims. Run relevant tests only against the authorized local lab if possible. Report findings by severity with file/line, reproduction and suggested minimal fix. Distinguish observed failures from hypotheses and unexecuted checks. Do not rewrite the app or move on to another milestone.
```

## Subsequent milestones
After review: send concrete findings to Claude for minimal fixes; run the tests yourself; record command and actual outcome. Explain the phase checkpoint in your own words. Then ask Claude to propose the next milestone only, following the same procedure. Keep commits small and reviewable. Never ask it to implement all phases in one pass.

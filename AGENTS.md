# Shared engineering rules for AI agents

- Independent sandbox, no Tactical ID access or affiliation. Synthetic data, authorized local endpoints only. Never expose admin credentials, Toxiproxy controls, broker or arbitrary target entry to public users.
- Keep one repository, lean Flask API, Flask-served UI, Docker Compose lab (roadmap v2, owner decision 2026-11-30; Next.js, Celery/RabbitMQ/Postgres and k3d/Helm are optional extras, not MVP). QA is the product: tests, evidence and the release verdict come first. Add dependencies by milestone, not all at once. No new features or abstractions without reason.
- Use established identity libraries. Validate signature, issuer, audience, expiration and permissions; do not implement custom authentication cryptography, password replication or secret logging.
- Assertions follow explicit documented lab policy. Distinguish baseline behavior, seeded defect, infrastructure failure, skipped case and measured result. No fake dashboards, test counts, evidence or coverage claims.
- Use bounded retries/timeouts, repeatable fixtures and cleanup. Failures cannot silently pass. Do not remove tests to make CI green.
- Keep diffs small; record commands and actual observed results. If unable to execute, say so. Do not deploy to remote resources, push commits, or modify unrelated files without owner approval.
- Review against requirements and test plan. For review-only tasks, report severity, file/line, reproduction, suggested fix and verification limitations; don't implement unsolicited changes.

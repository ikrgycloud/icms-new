# Release notes

## Deployment candidate

- Package the API and web workspace in one non-root image with a pinned runtime and separate migration job.
- Require verified PostgreSQL TLS, the expected schema revision, HTTPS and OIDC in staging and production.
- Verify Keycloak authentication with S256 and OTP and add a separate restricted database-role preflight.
- Define private RDS, ECR and ECS deployment infrastructure with an HTTPS load balancer and AWS WAF. Add a manual ECR publication workflow.

## 0.1.0 development milestone

- Added the versioned API, Alembic migrations and a PostgreSQL-backed local Compose environment.
- Added tenant provisioning, a scoped organization registry and time-bound role assignments.
- Added a verifiable tenant audit ledger and configurable sequential approvals.
- Connected staff admissions review, offer and acceptance recording, and student enrolment.
- Added scoped regulations, academic years, semesters, sections and course credits. Year and semester edits enforce calendar boundaries.
- Added optional same-institution initial section placement during enrolment.
- Added a React administration workspace, local demo provisioning and automated verification.

See [known issues](KNOWN_ISSUES.md) and [development status](../DEVELOPMENT_STATUS.md) for open requirements.

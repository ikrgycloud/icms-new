# Development status

## Current milestone

The versioned workspace implements a working path from educational-group provisioning through organization setup, scoped access, sequenced review and staff-driven enrolment. This is a development milestone on `develop`. Product acceptance is pending.

| Feature | Backend | Database | Frontend | Authorization | Workflow | Reporting | Testing | Known gaps or dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tenant provisioning | API and service | Group state and admin linkage | Platform workspace | Platform only | Provision, assign owner, suspend and reactivate | Platform group counts | API and browser | Billing, licensing, export and offboarding |
| Organization directory | Search, filters, pagination and writes | Migration and parent constraints | Registry and scoped filters | Active role and ancestry checks | Create, edit and suspend | In-scope counts and status chart | API and browser | Academic levels, shared service configuration and bulk actions |
| Roles and sessions | Scoped assignments, revocation, local and OIDC auth | User, role, grant and session tables | Access registry and role switching | Time, role and scope enforced | Account provisioning and revocation | Assignment lists | API, browser and signed-token tests | Live OIDC provider, default role catalog, delegation and access reviews |
| Audit ledger | Append and verify | Stream head, append-only entries and RLS | History and verification | Group permissions | Transactional event writes | Cursor-paged history | API, concurrency and browser | External audit anchor and retention |
| Approval inbox | Versioned sequential review | Templates, requests, decisions and RLS | Templates, inbox and decision screens | Maker-checker, scope and role eligibility | Approve, return, reject and cancel | State-filtered inbox and pending counts | API, concurrency and browser | Parallel and conditional approvals, delegation and SLA escalation |
| Admissions | Drafts, review integration, offers and acceptance | Application and admission-to-approval relationship | Staff queue and case screen | Group/institution permissions | Draft to enrolment; controlled withdrawal | Scoping, case lists and live counts | API and browser | Eligibility rules, merit lists, seats, fees and public portal |
| Student records | Enrollment conversion and search | Group-scoped unique registration and one enrollment per application | Student registry | Group/institution reader | Accepted offer to student | Scoped list and counts | API and browser | Full SIS and student self-service |
| Runtime | Database health and versioned OpenAPI | Alembic and PostgreSQL/SQLite | Same-origin SPA | Separate PostgreSQL roles | Local bootstrap and synthetic demo | Health endpoint | Compose, migration and startup checks | AWS, worker/broker, Redis and production monitoring |

## Module coverage

Percentages use **verified functional requirements ÷ functional requirements listed in the brief** for each module. Partial entries contribute zero. The reference repository's features and unrun acceptance tests contribute zero. See [individual requirements](docs/REQUIREMENTS_TRACEABILITY_MATRIX.md).

| Module | Status | Verified / required | Completion | Latest implementation |
| --- | --- | ---: | ---: | --- |
| 1. Platform administration | 1 verified, 1 partial | 1 / 9 | 11.1% | Current milestone |
| 2. Educational group management | 0 verified, 2 partial | 0 / 9 | 0.0% | Current milestone |
| 3. Institution and campus management | 0 verified, 4 partial | 0 / 10 | 0.0% | Current milestone |
| 4. Admissions and CRM | 1 verified, 5 partial | 1 / 21 | 4.8% | Current milestone |
| 5. Student information system | 1 verified, 2 partial | 1 / 16 | 6.2% | Current milestone |
| 6. Academic management | 0 verified, 1 partial | 0 / 17 | 0.0% | Current milestone |
| 7. Academic progression and rollover | Pending | 0 / 23 | 0.0% | — |
| 8. Timetable and scheduling | Pending | 0 / 12 | 0.0% | — |
| 9. Attendance management | Pending | 0 / 13 | 0.0% | — |
| 10. Examination management | Pending | 0 / 24 | 0.0% | — |
| 11. Learning management system | Pending | 0 / 15 | 0.0% | — |
| 12. Fee management | Pending | 0 / 20 | 0.0% | — |
| 13. Enterprise accounting and finance | Pending | 0 / 24 | 0.0% | — |
| 14. HR and employee management | Pending | 0 / 21 | 0.0% | — |
| 15. Payroll management | Pending | 0 / 21 | 0.0% | — |
| 16. Library management | Pending | 0 / 16 | 0.0% | — |
| 17. Hostel management | Pending | 0 / 14 | 0.0% | — |
| 18. Transportation management | Pending | 0 / 13 | 0.0% | — |
| 19. Procurement management | Pending | 0 / 13 | 0.0% | — |
| 20. Inventory management | Pending | 0 / 13 | 0.0% | — |
| 21. Asset and facilities management | Pending | 0 / 13 | 0.0% | — |
| 22. Research management | Pending | 0 / 12 | 0.0% | — |
| 23. Training and placement management | Pending | 0 / 12 | 0.0% | — |
| 24. Accreditation and quality assurance | Pending | 0 / 16 | 0.0% | — |
| 25. Alumni management | Pending | 0 / 9 | 0.0% | — |
| 26. Student welfare and grievances | Pending | 0 / 12 | 0.0% | — |
| 27. Health, safety and security | Pending | 0 / 9 | 0.0% | — |
| 28. Front office management | Pending | 0 / 10 | 0.0% | — |
| 29. Communication and notifications | Pending | 0 / 14 | 0.0% | — |
| 30. Document management | Pending | 0 / 14 | 0.0% | — |
| 31. Event and extracurricular management | Pending | 0 / 12 | 0.0% | — |
| 32. Service desk | Pending | 0 / 10 | 0.0% | — |
| 33. Integration hub | 0 verified, 1 partial | 0 / 17 | 0.0% | Current milestone |
| 34. Reports and business intelligence | 0 verified, 2 partial | 0 / 27 | 0.0% | Current milestone |
| 35. Data migration | Pending | 0 / 16 | 0.0% | — |
| 36. Mobile and self-service portals | 0 verified, 3 partial | 0 / 6 | 0.0% | Current milestone |
| 37. AI and intelligent automation | Pending | 0 / 10 | 0.0% | — |
| 38. System configuration and administration | 0 verified, 5 partial | 0 / 18 | 0.0% | Current milestone |

## Open dependencies

- Live OIDC and MFA verification needs a provisioned issuer, browser client, API audience, and a bound test subject. Automated checks use signed test tokens.
- Payment, regulatory, messaging, LMS, banking, biometric and other provider integrations need their approved specifications and sandbox access at the relevant phase.
- Production rollout, provider acceptance, recovery targets, performance targets and comprehensive user acceptance are pending.
- Published business workflows have no background notifications yet. Redis, the broker, workers, transactional outbox, Terraform, AWS and Jenkins are pending.

## Resume development

Extend the directory with academic regulations, years, semesters and sections, then link intake and enrolment to academic offerings. Expand governance with conditional routing, delegation and notifications before using approval decisions for finance or rollover. Preserve the staff admissions flow and run both SQLite and PostgreSQL regressions as the academic data model expands.

Repository source checkpoint is recorded in the Git history for this branch.

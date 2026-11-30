# Test strategy

The backend suite runs against disposable SQLite databases. When `ICMS_TEST_POSTGRES_URL` is set, it also runs the migrated API cases in uniquely named temporary schemas. Provide a PostgreSQL test database and a nonsuperuser role with schema creation permission and without `BYPASSRLS`. The fixture drops only its own newly created schema.

| Suite | Boundaries |
| --- | --- |
| Original API regression | Group and hierarchy isolation, foreign parent rejection and duplicates |
| Migrated API | Timed and revoked grants, role switching, origin checks, stale writes, suspended parents, audit chain concurrency and append-only triggers |
| Admissions and decisions | Maker-checker, institution isolation, template versions, concurrent decision conflict and idempotent enrolment |
| Academic catalog | Scoped access, credit precision, course codes, year and semester concurrency, and institution-checked placement |
| Course delivery | Same-regulation curriculum publication, preserved snapshots, scoped choices, concurrency for the last available seat and withdrawal. Prerequisite checks exercise cycle rejection, pending and failing results, passing publication, curriculum version isolation, the eligible-student picker, tenant scope and database guards. |
| Elective baskets | Scoped curriculum membership, invalid choice limits, concurrent registration across offerings, withdrawal and retry, immutable rules and PostgreSQL RLS. Graduation requires each basket's minimum published passes even when the student meets the overall minimum credits. |
| Course equivalency | Institution and role scope, retired source lookup, ambiguous mapping rejection, official course publication, prerequisite registration, bounded graduation credits, original academic history, immutable mappings and PostgreSQL RLS |
| Academic calendars | Scoped publishing, revision history, date validation, term visibility, holiday scheduling and rescheduling guards, existing booking protection, atomic concurrent publication and scheduling, PostgreSQL RLS and Chromium |
| Faculty allocation | Scoped staff directory and offering choices, semester dates, overlapping lead rules, time conflicts during allocation and scheduling, concurrent booking, past session protection, PostgreSQL RLS and Chromium |
| Faculty planning | Effective-dated windows and blocked dates, prospective policy conflict checks, weekly limit under concurrent booking, rescheduling without double counting, release on cancellation, finalized workload, instructor assignment checks, PostgreSQL RLS and Chromium |
| Teaching spaces | Classroom compatibility, lab capacity, practical session types, scoped room lookup, rescheduling preserves type, future reservation protection under concurrent edits, PostgreSQL RLS and Chromium |
| Timetable and attendance | Room and section conflicts, concurrent booking, semester limits, roster snapshots, permission and tenant checks, immutable finalized marks and totals |
| Attendance corrections | One concurrent request per mark, two-stage independent review, reviewer access, unchanged baseline, and effective marks after approval |
| Attendance eligibility | Exact percentage boundaries, late and excused rules, access to policy edits, finalized counts, and exclusion of withdrawn students from shortages |
| Internal assessments | Grade boundaries, semester and roster constraints, draft revisions, stale writes, scoped review, concurrent submission and publication, and database protection for published marks |
| Course results | Published-component selection, exact weights, stale roster previews, incomplete outcomes, independent approval, earned-credit reports and immutable batches |
| Academic rollover | Credit, result and attendance gates, reviewed exceptions, versioned snapshots, stale preview checks, concurrent application, enrollment history, independent reversal and destination registration safeguards |
| Student academic standing | Reviewed transitions, institution isolation, concurrent requests, idempotent application, registration holds, stale rollover prevention, immutable history and PostgreSQL RLS |
| Student profiles | Permission and institution boundaries, PostgreSQL RLS, migration and legacy email fallback, concurrent updates, scoped contacts, primary-contact uniqueness and audit redaction |
| Academic history | Scoped course and placement history, unpublished result omission, repeated credit counting, historical withdrawals, filters and authorized CSV |
| Graduation | Published criteria, required courses, date and policy validation, independent review, competing standing changes, immutable awards, concurrent retries, rollover and registration holds, and tenant and institution isolation |
| Alumni records | Award enforcement, identity-preserving concurrent conversion, employment and directory filters, archive and restore, audit redaction and PostgreSQL RLS |
| Section capacity | Concurrent last-seat enrollment, retry safety, full-section choices, rollback after limited rollover or reversal, direct database enforcement, and tenant and institution isolation |
| Student ID cards | Official identity snapshots, current standing, expiry and replacement, concurrent issue retries, immutable card history, role and tenant isolation, and Chromium verification and print layout |
| Individual placement | Unassigned enrollment, same-term authorization, independent reviews, concurrent application, changed capacity and position, closure, immutability, subsequent rollover, RLS and populated migration |
| Readmission placement | Later-term filtering, latest applied readmission, approval and capacity, standing changes after review, one placement per readmission and idempotent application |
| Migration and identity | Original data adoption, Alembic schema consistency and signed OIDC claim verification |
| Vitest | Scope-based directory navigation and query encoding |
| Playwright | Platform provisioning, directory, audit, mobile navigation, access, admissions, course registration, attendance, assessment publication, earned credits, rollover with reversal, standing changes and profile maintenance |

Run the browser suite using `scripts/test-browser.sh` after building the frontend. It starts a disposable SQLite-backed app and uses generated synthetic accounts. Set `ICMS_CHROMIUM_PATH` to use a compatible installed Chromium instead of Playwright's downloaded browser. GitHub Actions defines the build, lint, API and browser checks. CI run results are separate from locally executed checks.

The [deployment smoke test](DEPLOYMENT_GUIDE.md) also builds a disposable HTTPS and PostgreSQL staging environment, uses Chromium to sign in through a Keycloak OTP flow, and restores the group written through the browser into a separate database. Terraform tests use a mocked AWS provider to check the infrastructure configuration.

Performance, production recovery, institution identity-provider acceptance, accessibility certification and product acceptance are pending.

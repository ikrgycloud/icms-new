# Development status

## Current milestone

The application connects group provisioning and admissions to course delivery, attendance, published results, academic standing, reviewed rollover, graduation and alumni records. The student registry includes protected profiles and consolidated academic history. AWS rollout is deferred while application development continues. Product acceptance is pending.

| Feature | Backend | Database | Frontend | Authorization | Workflow | Reporting | Testing | Known gaps or dependencies |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tenant provisioning | API and service | Group state and admin linkage | Platform workspace | Platform only | Provision, assign owner, suspend and reactivate | Platform group counts | API and browser | Billing, licensing, export and offboarding |
| Organization directory | Search, filters, pagination and writes | Migration and parent constraints | Registry and scoped filters | Active role and ancestry checks | Create, edit and suspend | In-scope counts and status chart | API and browser | Shared service configuration and bulk actions |
| Academic structure and course catalog | Date policies, course codes and scoped lists | Course and placement migrations with PostgreSQL RLS | Academic structure and date filters | Same tenant and organization path | Create, edit and suspend with year and semester date validation | Searchable course and academic records | API, concurrency and browser | Broader regulation policies |
| Academic calendars | Publish event, holiday and milestone revisions and query applicable term dates | Revision `0024` stores immutable calendars under PostgreSQL RLS and coordinates calendar and timetable writes through the academic year | Academic structure calendar editor, revision browser and semester timetable | Scoped academic planning and read permissions | Publish within the academic year. A holiday requires clearing conflicting teaching session dates first. | Current year, revision history and filtered semester entries | SQLite, PostgreSQL, concurrency and Chromium | Institution-wide shared calendars and calendar feed integrations |
| Faculty and subject allocations | Maintain a scoped faculty directory and dated lead and co-instructor assignments | Revision `0025` scopes staff and offering relationships, protects teaching history and serializes schedule and allocation writes | Faculty directory, offering allocation panel and timetable instructor column | Academic readers, planners and schedulers within the organization hierarchy | Check term dates, lead coverage and instructor conflicts. An end or cancellation preserves past teaching dates. | Dated allocations and teaching session staff | SQLite, PostgreSQL, concurrency and Chromium | HR records and substitutions |
| Faculty availability and workload | Publish working hours, unavailable dates and a weekly teaching limit | Revision `0026` retains policy history with PostgreSQL RLS. Configuration, schedule and allocation writes share an institution lock. | Faculty planning editor and weekly time report | Scoped academic readers, planners and schedulers | Validate existing future bookings before publishing. Apply effective policies to new and rescheduled sessions and dated allocations. | Booked and finalized minutes, session count and weekly limit | SQLite, PostgreSQL, concurrency and Chromium | Staff self-service and HR leave integration |
| Roles and sessions | Scoped assignments, revocation, local and OIDC auth | User, role, grant and session tables | Access registry and role switching | Time, role and scope enforced | Account provisioning and revocation | Assignment lists | API, browser and signed-token tests | Institution IdP acceptance, default role catalog, delegation and access reviews |
| Audit ledger | Append and verify | Stream head, append-only entries and RLS | History and verification | Group permissions | Transactional event writes | Cursor-paged history | API, concurrency and browser | External audit anchor and retention |
| Approval inbox | Versioned sequential review | Templates, requests, decisions and RLS | Templates, inbox and decision screens | Maker-checker, scope and role eligibility | Approve, return, reject and cancel | State-filtered inbox and pending counts | API, concurrency and browser | Parallel and conditional approvals, delegation and SLA escalation |
| Admissions | Drafts, review integration, offers and acceptance | Application and admission-to-approval relationship | Staff queue and case screen | Group/institution permissions | Draft to enrolment with controlled withdrawal | Scoping, case lists and live counts | API and browser | Eligibility rules, merit lists, seats, fees and public portal |
| Student records | Enrollment conversion, section placement and search | Group-scoped unique registration, one enrollment per application and institution-checked placement | Student registry | Group/institution reader | Accepted offer to student with optional initial section | Scoped list and counts | API and browser | Full SIS and student self-service |
| Course delivery and registration | Publish revisions, manage offerings and register students | Published snapshots and section-linked rosters with PostgreSQL RLS | Course delivery workspace | Planner and registrar permissions within the academic hierarchy | Required or elective courses, registration controls, capacity enforcement and withdrawal | Version history and seat counts | API, concurrency and browser | Student self-service |
| Curriculum prerequisites | Configure a versioned course dependency graph and check eligibility | Revisions `0021` and `0023` link courses, enforce published passes or declared equivalents and protect rules with PostgreSQL RLS | Curriculum editor, version details and offering roster picker | Academic planner and registrar permissions within the assigned hierarchy | Publish an acyclic graph, then use scoped official course results to determine eligibility | Published rules and eligible-student lookup | SQLite, PostgreSQL and browser | Cross-institution transfer credits |
| Elective baskets | Publish named options, enforce registration limits and require published passes for graduation | Revision `0022` stores scoped immutable choices and checks the limit under the student lock | Curriculum editor, roster picker and graduation evidence | Scoped academic planning, registrar and graduation permissions | Register within the published basket limit and present official completion evidence for independent graduation review | Version, active choices and completed passes | SQLite, PostgreSQL, concurrency and browser | Student-initiated selection and request windows |
| Course equivalency | Map institution coursework to a replacement in one curriculum version | Revision `0023` preserves one target per source, freezes source labels and protects rows with PostgreSQL RLS and scope constraints | Prior course selector, version history, registrar picker and reviewed graduation evidence | Scoped academic planning, registrar and graduation permissions | Recognize only published passes. Graduation caps equivalent credits at the replacement value and counts one result per target. | Replacement course, source result and awarded credit evidence | SQLite, PostgreSQL and browser | Cross-institution credit recognition and transfer intake |
| Teaching timetable | Create, reschedule and cancel dated sessions with overlap detection | Campus rooms and teaching sessions with PostgreSQL RLS | Rooms registry and section timetable | Scheduler permission within the academic hierarchy | Check campus-local room, section, holiday and faculty constraints including weekly load | Section schedule with assigned instructors | API, concurrency and browser | Recurring times, timetable approvals and auto-generation |
| Laboratory scheduling | Configure teaching spaces and book practical sessions within seat limits | Revision `0027` adds room and session types with inherited PostgreSQL RLS and checks booked capacity during concurrent writes | Room forms, compatible space picker and session type filters | Scoped directory writers, planners and schedulers | Book practical sessions in laboratories. Scheduled room types and seat counts govern room and offering edits. | Classroom and lab registries, seating and filtered timetable | SQLite, PostgreSQL, concurrency and Chromium | Equipment-specific reservations and practical examination timetables |
| Student attendance | Save drafts, finalize student marks and submit corrections | Scoped roster snapshots, frozen baseline marks and append-only corrections | Attendance editor, correction history and reviewer screen | Attendance permissions and independent approver eligibility | Snapshots course registrations at first save and applies revisions after final approval | Per-student counts across finalized sessions | API, concurrency and browser | Daily, faculty and staff attendance, notifications and external capture |
| Attendance eligibility | Configure minimum, late and excused handling for an offering | Fixed-precision thresholds and policy versions with PostgreSQL RLS | Eligibility report on each course offering | Separate read and policy permissions within the academic hierarchy | Versioned policy updates with audit history | Finalized counts, percentages, eligibility and shortages | API and browser | Progression, exam registration and parent notifications |
| Internal assessments | Setup, selected draft marks, grade bands and result reports | Scoped roster, approval history and immutable publication with PostgreSQL RLS | Assessment workspace, approval links and published register | Separate mark, review, publish and results-read permissions | Independent marks verification and result approval before final publication | Points, grade, outcome and totals | SQLite, PostgreSQL, concurrency and browser | External and practical exams, GPA and transcripts |
| Course completion and credits | Weighted previews, reviewed result batches and credit publication | Immutable roster outcomes and published credit snapshots with PostgreSQL RLS | Offering preview, review links and published result report | Separate preparation, review and publication permissions | Policy and roster pinned at submission. Passing outcomes earn curriculum credits at publication. | Weighted percentage, completion outcome and earned credits | SQLite, PostgreSQL, concurrency and browser | Revaluation, practical and external results |
| Academic rollover | Versioned policies, eligibility snapshots, exceptions, execution and reversal | Scoped rosters and current placements with PostgreSQL RLS and approval guards | Policy, preview, review, reconciliation and placement history | Separate planning, exception, review and execution controls | Independent approval for placement and reversal. Applies in one transaction. | Term or cumulative credit, attendance and backlog reasons | SQLite, PostgreSQL, concurrency and browser | Transfer certificates and fee carry-forward |
| Section capacity | Versioned seat limit and assigned-student count | Revision `0017` shares a section lock across capacity updates, enrollment, rollover and reversal. PostgreSQL RLS and database checks protect limits. | Section capacity panel and destination availability in the rollover preview | Progression read and management permissions | Optional limits, atomic last-seat allocation and capacity checks before moving a reviewed roster | Assigned count, capacity and availability | SQLite, PostgreSQL, concurrency and browser | Admission seat pools, general transfer and readmission placement |
| Reviewed section assignment and transfer | Individual assignment, same-semester transfer and closure of approved requests | Revision `0019` lets the current placement reference an approved individual change or rollover. PostgreSQL RLS protects movement history. | Student placement page, destination choices, review and application | Scoped placement management and independent approvers | Checks standing, source course registrations, current placement and destination capacity under shared locks | Preserved enrollment and consolidated movement history | SQLite, PostgreSQL, populated migration, concurrency and browser | Cross-institution and inter-program transfers, transfer credits and readmission intake |
| Student academic standing | Scoped transition requests, decisions and application | Revision `0012` with PostgreSQL RLS and immutable transition history | Filtered student registry, standing history and review | Registrar permissions and independent institution reviewer | Detain, suspend, reinstate, record absconded status, discontinue, record expiry and restore active standing | Current standing and applied history | SQLite, PostgreSQL, concurrency and browser | Readmission intake and fees |
| Later-term readmission placement | Current readmission validation, scoped destinations and confirmed placement | Revision `0020` links an applied placement to one approved readmission under PostgreSQL RLS and a uniqueness constraint | Standing, placement review and enrollment history | Scoped registrar and independent reviewers | Resolve standing, review the later-term placement, validate current evidence and assign a seat | Preserved registration identity and linked movement history | SQLite, PostgreSQL, concurrency and browser | Financial clearance, documents and configurable re-entry policy |
| Student profiles and contacts | Personal details and guardian and emergency contact maintenance | Revision `0013` with scoped foreign keys, PostgreSQL RLS and primary contact constraints | Profile detail, edit forms and contact lists | Dedicated institution or group permissions | Versioned edits, selectable primary contact per kind and privacy-safe audit | Scoped current profile and contacts | SQLite, PostgreSQL, concurrency and browser | Applicant contact intake, guardian portal accounts and privacy retention policy |
| Student ID cards | Issuance, verification, revocation and replacement | Revision `0018` with scoped student identity, PostgreSQL RLS and immutable issued card records | Card register, print view and verification screen | Separate institute or group permissions for history, issuance and verification | One open card per student. Expiry, revocation and standing determine verification. | Card validity and retained issue history | SQLite, PostgreSQL, concurrency and Chromium print checks | Student self-service and mobile wallet integration |
| Academic history | Scoped coursework, official results, earned credit totals and placement history | Revision `0014` indexes student registrations. Reads reuse tenant-protected result and placement records. | Enrollment history, course filters, CSV download and reviewed movement history | Separate history read and CSV export permissions | Pending outcomes remain private. Historical attempts and withdrawals are visible. | Paged coursework and filtered, audited CSV | SQLite, PostgreSQL and browser | Official transcript issuance and transfer credits |
| Reviewed graduation | Curriculum and credit policy, eligibility preview, review and award | Revision `0015` uses PostgreSQL RLS and retains one immutable award per student | Eligibility, versioned policy, independent review, course evidence and registrar award | Separate configuration, submission, review and award permissions | Published evidence is frozen. Awarding records graduated standing and blocks future registration and movement. | Qualification, date, credits and course evidence | SQLite, PostgreSQL, concurrency and browser | Financial clearance and formal certificates |
| Alumni conversion and directory | Award-linked registration, employment details and archive | Revision `0016` uses PostgreSQL RLS and preserves the graduate's existing identity | Graduation handoff, alumni directory and employment profile | Dedicated institution or group read and maintenance permissions | Idempotent conversion from an awarded graduation. Archive and restore retain the record. | Search by employer, student, institution and award year | SQLite, PostgreSQL, concurrency and browser | Legacy intake, self-service and engagement workflows |
| Runtime | Schema-aware readiness and startup gates | Verified PostgreSQL TLS, separate runtime and migration roles and Alembic locking | Same-origin release image | Keycloak-compatible OIDC with PKCE and MFA ACR | Release preflight, standalone bootstrap, Compose, ECS migration and GitHub image publication workflow | Request logs and health endpoints | Automated app and infrastructure checks | Target-account rollout, Redis, worker/broker and production monitoring |

## Module coverage

Percentages use **verified functional requirements ÷ functional requirements listed in the brief** for each module. Partial entries contribute zero. The reference repository's features and unrun acceptance tests contribute zero. See [individual requirements](docs/REQUIREMENTS_TRACEABILITY_MATRIX.md).

The tracker has 58 of 561 requirements verified (10.3%), with 44 partial and 459 pending.

| Module | Status | Verified / required | Completion | Latest implementation |
| --- | --- | ---: | ---: | --- |
| 1. Platform administration | 1 verified, 1 partial | 1 / 9 | 11.1% | Foundation milestone |
| 2. Educational group management | 0 verified, 2 partial | 0 / 9 | 0.0% | Academic milestone |
| 3. Institution and campus management | 0 verified, 4 partial | 0 / 10 | 0.0% | Foundation milestone |
| 4. Admissions and CRM | 1 verified, 6 partial | 1 / 21 | 4.8% | Section capacity milestone |
| 5. Student information system | 10 verified, 3 partial | 10 / 16 | 62.5% | Readmission placement milestone |
| 6. Academic management | 12 verified, 3 partial | 12 / 17 | 70.6% | Faculty allocation milestone |
| 7. Academic progression and rollover | 17 verified, 3 partial | 17 / 23 | 73.9% | Readmission placement milestone |
| 8. Timetable and scheduling | 7 verified, 2 partial | 7 / 12 | 58.3% | Laboratory scheduling milestone |
| 9. Attendance management | 7 verified, 0 partial | 7 / 13 | 53.8% | Attendance eligibility milestone |
| 10. Examination management | 1 verified, 6 partial | 1 / 24 | 4.2% | Internal assessment milestone |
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
| 25. Alumni management | 2 verified, 1 partial | 2 / 9 | 22.2% | Alumni conversion milestone |
| 26. Student welfare and grievances | Pending | 0 / 12 | 0.0% | — |
| 27. Health, safety and security | Pending | 0 / 9 | 0.0% | — |
| 28. Front office management | Pending | 0 / 10 | 0.0% | — |
| 29. Communication and notifications | Pending | 0 / 14 | 0.0% | — |
| 30. Document management | Pending | 0 / 14 | 0.0% | — |
| 31. Event and extracurricular management | Pending | 0 / 12 | 0.0% | — |
| 32. Service desk | Pending | 0 / 10 | 0.0% | — |
| 33. Integration hub | 0 verified, 1 partial | 0 / 17 | 0.0% | Deployment milestone |
| 34. Reports and business intelligence | 0 verified, 4 partial | 0 / 27 | 0.0% | Academic history milestone |
| 35. Data migration | Pending | 0 / 16 | 0.0% | — |
| 36. Mobile and self-service portals | 0 verified, 3 partial | 0 / 6 | 0.0% | Foundation milestone |
| 37. AI and intelligent automation | Pending | 0 / 10 | 0.0% | — |
| 38. System configuration and administration | 0 verified, 5 partial | 0 / 18 | 0.0% | Deployment milestone |

## Verification recorded for this checkpoint

- Pytest passed 70 cases across SQLite and PostgreSQL. Laboratory checks covered room type and capacity, scoped choices, room and offering edits, concurrent booking, preservation of session type and tenant isolation.
- Nine Chromium flows passed, including adding a laboratory with eight seats, booking it for a practical session and filtering the timetable by type.
- Frontend build, TypeScript, ESLint, Vitest and Ruff passed. SQLite and PostgreSQL round-trips from `0026` through `0027` passed with no metadata differences.

## Deployment candidate verification

- The image built from `79cd69b` passed the local release smoke test using schema revision `0015`. Chromium signed in and out with Keycloak S256 and OTP. The fixture restored a PostgreSQL backup and verified the group created through the browser.
- The local release package for `a140f99` assembled from the verified runtime layers and rebuilt application bundle. Docker storage was exhausted during its release smoke setup before the migration container launched. The newer release smoke remains pending.
- The release image passed on an HTTPS staging fixture with PostgreSQL certificate verification, a restricted SQL role and a separate migration role. Preflight rejected the migration role for application runtime.
- Chromium completed Keycloak S256 PKCE, OTP, platform subject binding, group provisioning and federated sign-out. A PostgreSQL dump was restored to a fresh fixture database and the provisioned group was verified.
- Both AWS Terraform roots passed validation and three mocked plan tests. Account-specific AWS verification remains pending.

## Open dependencies

- The target institution needs its own configured Keycloak-compatible realm, MFA flow, browser client, API audience and administrator subject. The release smoke test uses an isolated Keycloak realm.
- Payment, regulatory, messaging, LMS, banking, biometric and other provider integrations need their approved specifications and sandbox access at the relevant phase.
- AWS resources and image publication require the target account and role, VPC subnets, domain and ACM certificate. The Terraform plans have offline test coverage. Account-specific staging, production rollout, recovery targets, performance targets and comprehensive user acceptance are pending.
- Background notifications, Redis, the broker, workers and the transactional outbox remain pending. The release build script can run in an existing Jenkins job.

## Resume development

Add independently reviewed instructor substitutions for individual teaching sessions. Use the approved substitute in timetable conflicts, attendance context and workload reporting. Continue with timetable reviews and the remaining academic and student workflows.

| Source milestone | Git commit |
| --- | --- |
| Foundation milestone | `ae9d59dc05c6ef93bbb25696f0371ea982c1444e` |
| Academic milestone | `b0ae3f6a49ece03b3832dff608b02a0dc7c98129` |
| Deployment candidate | `92bcbf650cf2d8dc855197c28dd318d2e0ead018` |
| Course delivery and attendance milestone | `e0737b7fd67f1b2b8185f86070d0ad1e286ac9ba` |
| Attendance correction milestone | `ce33180e93b532d5dd02fc4ec2e715fceaa06fa4` |
| Attendance eligibility milestone | `f5b47bba994874123f4e665e151feea9e1c453af` |
| Internal assessment milestone | `60013144af4b6224e66d4ad2a77b0d8f116aafdf` |
| Course completion milestone | `3fe1c4eeb01c7d5871abd8e5125b719cb59b3adc` |
| Academic rollover milestone | `9365cec83f19dbd36e340b8364a1888c9a15f513` |
| Student academic standing milestone | `d9f239fde8511433150f39c8593126fcf0dba222` |
| Student profile milestone | `efd76146b7b27b047158cc31ca11db7d74f7c5fd` |
| Academic history milestone | `8bb1eb01c133fe0dfd8906ba9c294f1830a5845f` |
| Reviewed graduation milestone | `79cd69b2be965b24c4b6308cc9f4bf2ccf827769` |
| Alumni conversion milestone | `447476326c05b9fa463717ed21cce8e644bc84ea` |
| Section capacity milestone | `0d5d29c17789d566227012d3397e884358941419` |
| Student ID card milestone | `c8c7e4ee2a4216b7f3b949184c49ebe30dd6dc54` |
| Reviewed section placement milestone | `6ed30d1daf7f0f2faa860a3cd7ab96127a4f2e9c` |
| Later-term readmission placement milestone | `46a6932598b1eeacaa57aecd4986315a12615f13` |
| Curriculum prerequisite milestone | `d2639ff1f1b565dfd8cff04815c80be746fb9827` |
| Elective basket milestone | `33c5aabb92385da787e6b8eef795d80a9f313ee8` |
| Course equivalency milestone | `01c0ee48ad14b71fbad98e191deb8b0e910f105e` |
| Academic calendar milestone | `604e9dad416420cfa82956706c47026ff1e434fe` |
| Faculty allocation milestone | `ecb1ee4214b3c92fca7f8364d0dde39d9c9fb7a2` |
| Faculty planning milestone | `a140f99712e2921cb85ddab5a1319f1ca423bed9` |

Use `feature/*` for work toward `develop` and `hotfix/*` for targeted fixes. Use `release/*` and a reviewed merge checkpoint before promotion to `main`.

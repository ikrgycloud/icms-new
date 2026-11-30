# Release notes

## Laboratory scheduling

- Classify teaching spaces and publish practical sessions in laboratories with seating capacity.
- Filter the timetable by session type. Capacity and room type changes respect existing future reservations.

## Faculty availability and workload

- Publish availability windows, unavailable dates and an optional per-week teaching limit for a faculty member.
- Check the policy during timetable changes and dated allocations. Report booked and finalized teaching minutes for the selected week.

## Faculty and subject allocation

- Maintain teaching staff by department and allocate leads and co-instructors for dates in the semester.
- Show instructors in the timetable and reject concurrent classes for a shared instructor. End allocations with an audit reason while preserving past teaching.

## Academic calendars

- Publish events, holiday ranges and academic windows by year. Browse the retained revisions and view applicable dates in each section's timetable.
- Scheduling, rescheduling and calendar publication check for conflicting teaching and holiday dates.

## Course equivalency

- Publish mappings from historical institution courses to replacements in a curriculum version.
- Use original published passes to satisfy prerequisite and graduation requirements. Reviewed graduation evidence identifies the accepted course and awards the equivalent credit once.

## Elective baskets

- Publish named elective options with an active choice limit per section and a minimum of published passes for graduation.
- Apply choice limits in the registrar's picker and registration writes. Graduation review includes the official passes for each basket.

## Curriculum prerequisites

- Publish prerequisite rules with a curriculum version and inspect the rules on its course offerings.
- The roster picker and registration checks use published passes for every prerequisite in the student's institution.

## Later-term readmission placement

- Use a current, applied readmission to request a later semester in the same regulation.
- Apply the independently approved placement once while preserving the student identity, source enrollment and coursework.

## Reviewed individual section changes

- Assign a section to an unassigned student or submit a same-semester section transfer for independent review.
- Apply the approved change within scope and capacity. An inapplicable approval can be closed with a reason.
- Consolidate individual section changes, enrollment and rollovers in academic history.

## Student ID cards

- Issue and print student ID cards from the enrolled student record.
- Verify a card number within an authorized institution or group. Verification reflects expiry, revocation and active academic holds.
- Replace expired cards and retain issued and revoked cards in the register.

## Section capacity

- Set a section limit and view assigned and available seats in Academic progression.
- Initial enrollment and reviewed rollovers respect the available seats. Reversal checks capacity before restoring students to the source section.

## Alumni conversion and directory

- Convert an awarded graduate using the existing student identity and qualification.
- Find alumni by institution, award year, status or employer, and maintain contact and employment details.
- Archive and restore records with a retained audit trail.

## Reviewed graduation

- Define curriculum and credit requirements, check eligibility and submit the published course evidence for independent review.
- Award the approved qualification and record graduated standing while retaining the student's placement and course history.

## Academic history and course export

- View original and current placement, rollover and reversal history, coursework and published results on the student's academic record.
- Filter by academic year or result and export matching coursework with a separate permission. Credit totals count the highest award once for a repeated course.

## Protected student profiles and contacts

- Maintain personal contact details and birth dates from the student registry.
- Add, edit or remove guardians and emergency contacts and select a primary contact of each kind.
- Profile access is independently scoped. Audit events record changed fields or contact identifiers without storing contact details.

## Reviewed student academic standing

- Staff can request, review and apply academic standing changes while retaining the student's enrollment and course records.
- The student registry shows and filters academic standing. Course registration and rollover respect the applied standing.

## Reviewed academic rollover

- Configure progression policy and preview credit, result, attendance and backlog checks for each student.
- Review exceptions and apply authorized semester and year placements in one transaction.
- Reconcile applied placements and approve reversals while retaining original enrollment and course history.

## Published course results and earned credits

- Preview weighted outcomes from published assessments. Submit a frozen roster and result snapshot for independent review.
- Publish the approved batch and release curriculum credits for passing results.

## Internal assessments and results

- Configure internal assessments and grade bands on course offerings and record scores or absences against the registered roster.
- Verify marks and approve results through separate reviewers. Publish immutable registers for scoped results readers.

## Course delivery, timetable and attendance

- Publish versioned curricula with required and elective courses. Offer a published course to a section and manage its registration capacity.
- Register or withdraw placed students and retain the roster's registration state.
- Maintain campus rooms and schedule, reschedule or cancel dated teaching sessions with room and section conflict checks.
- Save and finalize student attendance sheets, and view totals for finalized sessions of a course offering.
- Route corrections to independent attendance reviewers. The sheet and totals reflect final approvals and preserve the baseline marks.
- Set offering-level attendance rules and filter the roster for students below the minimum.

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

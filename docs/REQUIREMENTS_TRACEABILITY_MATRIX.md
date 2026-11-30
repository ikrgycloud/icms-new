# Requirements traceability matrix

The IDs below track the individual functional requirements in the 38 modules of the ICMS Enterprise development brief. Verified means the listed operation has implemented and checked database, API, business policy, authorization and browser flows for its defined scope. Partial denotes an implemented subset or a remaining verification dependency. Pending denotes work that has not started in the target. Production acceptance gates are tracked separately.

## 1. Platform administration

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M01.01 | Tenant provisioning | Verified | Platform provisioning and initial administrator. API and browser checks. |
| M01.02 | Subscription plans | Pending | — |
| M01.03 | Licensing | Pending | — |
| M01.04 | Feature management | Pending | — |
| M01.05 | Customer onboarding | Partial | Group and administrator provisioning. Subscription and offboarding remain open. |
| M01.06 | Platform health dashboard | Pending | — |
| M01.07 | Tenant usage analytics | Pending | — |
| M01.08 | Support administration | Pending | — |
| M01.09 | Configuration management | Pending | — |

## 2. Educational group management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M02.01 | Group organizational structure | Partial | Group through section directory. Shared service configuration and organization policy remain open. |
| M02.02 | Board management | Pending | — |
| M02.03 | Institution management | Partial | Institution registry, search, edit and suspension. Bulk operations and configurable operations remain open. |
| M02.04 | Group strategic planning | Pending | — |
| M02.05 | Group policies | Pending | — |
| M02.06 | Consolidated academic performance | Pending | — |
| M02.07 | Consolidated financial performance | Pending | — |
| M02.08 | Shared service management | Pending | — |
| M02.09 | Institution comparison dashboards | Pending | — |

## 3. Institution and campus management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M03.01 | Institutional profile | Partial | Name, category, city and status. Profile details and branding remain open. |
| M03.02 | Campus management | Partial | Scoped campus creation, updates and status. Facilities and bulk operations remain open. |
| M03.03 | Schools and faculties | Partial | Optional school on a campus with a same-campus department link. |
| M03.04 | Departments | Partial | Scoped department records under a campus. Designations and operational policies remain open. |
| M03.05 | Buildings | Pending | — |
| M03.06 | Classrooms | Pending | — |
| M03.07 | Laboratories | Pending | — |
| M03.08 | Facilities | Pending | — |
| M03.09 | Institutional branding | Pending | — |
| M03.10 | Organizational designations | Pending | — |

## 4. Admissions and CRM

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M04.01 | Admission campaigns | Pending | — |
| M04.02 | Lead management | Pending | — |
| M04.03 | Enquiries | Pending | — |
| M04.04 | Prospect management | Pending | — |
| M04.05 | Online applications | Partial | Staff create and edit drafts in the web workspace. Self-service submission remains open. |
| M04.06 | Application fees | Pending | — |
| M04.07 | Eligibility verification | Pending | — |
| M04.08 | Document verification | Pending | — |
| M04.09 | Entrance examinations | Pending | — |
| M04.10 | Interviews | Pending | — |
| M04.11 | Merit lists | Pending | — |
| M04.12 | Counselling | Pending | — |
| M04.13 | Seat allocation | Partial | Optional placement at enrolment takes an available seat under a section limit. Concurrent enrolments serialize on the section. Program seat pools, reservation categories and merit-based allocation remain open. |
| M04.14 | Reservation categories | Pending | — |
| M04.15 | Admission offers | Partial | Staff record an approved application's offer. Automated generation and delivery remain open. |
| M04.16 | Offer acceptance | Partial | Staff record the applicant's acceptance. Applicant self-service remains open. |
| M04.17 | Admission cancellation | Partial | Staff can withdraw permitted applications before enrolment. Other cancellation rules remain open. |
| M04.18 | Waitlists | Pending | — |
| M04.19 | Enrollment conversion | Verified | Approved and accepted application creates one scoped student with optional verified initial placement. API and browser checks. |
| M04.20 | Applicant portal | Pending | — |
| M04.21 | Admission analytics | Partial | Scoped application count and filtered list. Trend and conversion reporting remain open. |

## 5. Student information system

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M05.01 | Student registration | Partial | Staff register accepting applicants. Standalone registration and related student data remain open. |
| M05.02 | Unique student identity | Verified | Application-linked UUID and group-unique registration number. API checks. |
| M05.03 | Personal profile | Verified | Authorized group or institution staff can view enrollment identity and maintain preferred name, birth date and contact details. The initial email comes from admission. Versioned writes and audit evidence were verified in revision `0013`. |
| M05.04 | Guardian details | Verified | Staff maintain multiple identified guardians with relationships, contact details and a selectable primary guardian. Access, changes and primary selection are verified. |
| M05.05 | Academic history | Verified | A scoped student record shows original and current placement, applied movements and reversals, registered and withdrawn coursework, published outcomes and earned credits. Repeated courses award at most the highest published credit once. Filters and the authorized CSV are exercised in API and Chromium checks. |
| M05.06 | Emergency contacts | Verified | Staff add, edit and remove emergency contacts with a validated phone number and an optional primary contact. These are scoped to the student, independent of guardian entries. |
| M05.07 | Student documents | Pending | — |
| M05.08 | Scholarships | Pending | — |
| M05.09 | Transfers | Partial | Reviewed transfers move a student between sections in the current semester and institution after active source registrations are withdrawn. Cross-institution and inter-program rules and transfer credits remain open. |
| M05.10 | Re-admission | Partial | An approved readmission restores active standing for an absconded, discontinued or expired student. A separate reviewed placement can move the same student into a later semester of the same regulation. Supporting documents, fee eligibility and re-entry intake policies remain open. |
| M05.11 | Course registration | Verified | Scoped registrar workflow for section rosters, seat limits, registration windows controlled by staff, and withdrawal. API, concurrency and browser checks. |
| M05.12 | Student status history | Verified | Student records show and filter current standing. The scoped history preserves each request, linked decision and applied transition in revision `0012`. SQLite, PostgreSQL and Chromium checks. |
| M05.13 | Student ID card | Verified | Scoped staff issue, print, verify, replace and revoke cards tied to the official student identity. Issued cards retain their original details. Verification reflects expiry, revocation and academic standing. |
| M05.14 | Disciplinary records | Pending | — |
| M05.15 | Graduation | Verified | A registrar reviews credits and completed required courses, requests independent approval and awards the qualification. The registry shows graduated standing and links to the retained award and course evidence. |
| M05.16 | Alumni conversion | Verified | Staff convert an awarded graduate into one scoped alumni record linked to the same student and qualification. Concurrent and repeated conversion returns the existing record. |

## 6. Academic management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M06.01 | Academic years | Verified | Scoped year registry, date ranges and checks against existing semesters. |
| M06.02 | Terms and semesters | Verified | Time-bounded periods, status, calendar validation and year filters. |
| M06.03 | Academic regulations | Partial | Regulation directory organized by program. Versioned academic policies remain open. |
| M06.04 | Academic calendars | Verified | Revision `0024` publishes academic year entries with date validation, immutable revisions and scoped year and semester views. API, PostgreSQL RLS, concurrency and Chromium checks. |
| M06.05 | Programs | Partial | Program directory with regulations, course catalog and curriculum versions. Broader academic policies remain open. |
| M06.06 | Courses and subjects | Verified | Scoped, searchable course catalog with program-unique codes and status. |
| M06.07 | Credits | Verified | Fixed-precision course credit configuration. Earned credit and progression are tracked in Module 7. |
| M06.08 | Curriculum | Verified | Publish successive curriculum snapshots with course codes, labels, credits and requirements. Offerings retain the selected version. API and browser checks. |
| M06.09 | Electives | Partial | Revision `0022` publishes immutable baskets, limits active selections in each section and records minimum completed passes in graduation review. Registrar lookup, concurrent registration and PostgreSQL RLS verified. Student-initiated selection and request windows remain open. |
| M06.10 | Prerequisites | Verified | Curriculum revision `0021` publishes an acyclic prerequisite graph. The registrar picker, registration API and database guards require published passing course results in the same institution. Version isolation, PostgreSQL RLS and Chromium verified. |
| M06.11 | Course equivalency | Verified | Revision `0023` publishes a directed prior-course mapping within the institution. Published passes satisfy the mapped prerequisite and graduation course once, with capped credits and source evidence. Original coursework, version isolation, PostgreSQL RLS and the browser workflow were verified. Cross-institution credit awards are tracked in M05.09. |
| M06.12 | Course offerings | Verified | Section offerings use an eligible curriculum course and have a versioned capacity and open or closed registration state. API and browser checks. |
| M06.13 | Faculty allocations | Verified | Revision `0025` records scoped teaching faculty, dated lead and co-instructor allocations, audited end dates and preserved past teaching. API, PostgreSQL RLS, concurrency and Chromium checked. |
| M06.14 | Section allocation | Verified | Authorized staff assign unplaced students and request same-semester changes. Independent approval, current-position checks, assigned-seat capacity and required course withdrawals govern application. Initial placement and movement history are preserved. |
| M06.15 | Academic plans | Pending | — |
| M06.16 | Course completion | Verified | Weighted published assessments produce scoped course completion outcomes and curriculum credits. Independent review and immutable publication preserve the result roster. API and browser checks. |
| M06.17 | Academic monitoring | Pending | — |

## 7. Academic progression and rollover

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M07.01 | Semester promotion | Verified | An independent approval authorizes a snapshot of eligible students to move to a later term in the same academic year and regulation. |
| M07.02 | Year promotion | Verified | A reviewed and applied rollover can advance students to a later academic year of the same regulation. |
| M07.03 | Credit-based progression | Verified | Regulation policy evaluates published credits for the source term or cumulative terms. Repeated courses count once at the highest earned credit value. |
| M07.04 | Attendance-based eligibility | Verified | An enabled progression gate uses finalized attendance, approved corrections and the current offering thresholds to hold students below the minimum or with missing evidence. |
| M07.05 | Examination-based eligibility | Partial | Optional minimum published course result percentage gates advancement. Examination series and external result integration remain open. |
| M07.06 | Backlog subjects | Partial | Rollover reports list failed course codes and compare their count with the regulation policy. Backlog registration and clearance remain open. |
| M07.07 | Supplementary examinations | Pending | — |
| M07.08 | Detention | Verified | Independently reviewed detention holds the student in rollover and blocks stale approved movements and progression exceptions from overriding standing. |
| M07.09 | Suspension | Verified | Independently reviewed suspension blocks new course registration and progression. The student registry and standing history reflect the applied decision. |
| M07.10 | Reinstatement | Verified | A reviewed transition from detention or suspension restores active standing and releases the academic hold. |
| M07.11 | Absconded students | Verified | A reviewed absconded transition records the reason and blocks further registrations and rollover until readmission or discontinuation. |
| M07.12 | Discontinued students | Verified | A reviewed discontinuation preserves historical enrollment and blocks new registration and rollover. |
| M07.13 | Expired registration | Verified | Staff record and apply independently reviewed expiry. Course registration and rollover reflect the expired standing. |
| M07.14 | Readmission | Partial | Reviewed readmission restores active standing and authorizes one separately approved later-semester placement within the regulation. The last standing change, original placement, active registrations and seats are checked before application. Financial clearance and configurable re-entry policies remain open. |
| M07.15 | Graduation | Verified | A regulation-level policy sets a published curriculum, qualification and minimum credits. An approved request retains the policy and course evidence and can be awarded once while the student remains eligible for the reviewed placement and standing. |
| M07.16 | Transfer certificates | Pending | — |
| M07.17 | Outstanding fee carry-forward | Pending | — |
| M07.18 | Historical enrollment preservation | Verified | Initial placements, source registrations and official course results stay linked to their original records. Applied rollovers and reversals appear in student placement history. |
| M07.19 | Policy-based exceptional approvals | Verified | A regulation must permit exceptions and an authorized planner supplies a reason for each held student included. The exception becomes part of the independently approved snapshot. |
| M07.20 | Preview before rollover | Verified | A paged preview shows eligibility, credits, backlogs and reasons. A changed roster or policy requires a fresh preview at submission. |
| M07.21 | Approval before execution | Verified | The API and database require an approved rollover before any student placement moves. |
| M07.22 | Idempotent bulk processing | Verified | Source and destination locks and atomic placement writes serialize overlapping runs. A concurrent retry returns the original applied outcome. |
| M07.23 | Reconciliation and controlled reversal | Verified | Reports compare selected students with their current placements. A separately approved reversal restores the source when no destination course records exist and the approved placements still match. |

## 8. Timetable and scheduling

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M08.01 | Faculty availability | Verified | Revision `0026` versions weekly working hours and unavailable date ranges. Scheduling, rescheduling, allocation of existing sessions and policy updates check the effective availability. Scoped API, PostgreSQL RLS and Chromium evidence. |
| M08.02 | Faculty workload | Verified | Faculty planners configure a weekly teaching-minute limit. Concurrent bookings enforce the available load and the report shows booked and finalized minutes. API, concurrency and Chromium checked. |
| M08.03 | Subject allocation | Verified | A planner allocates instructors to actual subject offerings for dates in the semester. Existing schedules are checked for conflicts and the section timetable displays applicable instructors. |
| M08.04 | Classroom allocation | Verified | Campus room directory and room assignment for dated teaching sessions. API and browser checks. |
| M08.05 | Laboratory scheduling | Verified | Revision `0027` classifies laboratories, requires capacity and filters practical bookings to eligible rooms. Concurrent room edits, offering seat changes, room and section conflicts, scoped access and Chromium checked. |
| M08.06 | Timetable generation | Partial | Staff schedule, reschedule, cancel and view section sessions. Recurrence and automatic generation remain open. |
| M08.07 | Conflict detection | Partial | Rooms, sections, holiday dates, assigned faculty, availability, weekly load, laboratory type and configured room seats are checked in concurrent writes. Equipment and other activity overlaps remain open. |
| M08.08 | Substitution management | Pending | — |
| M08.09 | Academic timetable approvals | Pending | — |
| M08.10 | Examination timetables | Pending | — |
| M08.11 | Event calendars | Verified | Academic planners publish dated year events, milestones and academic windows. Year calendars retain revision history and the timetable shows applicable semester dates. API and Chromium checked. |
| M08.12 | Holiday calendars | Verified | Published full-day holiday ranges appear in the semester view and block conflicting teaching dates. Concurrent publication and scheduling, database guards and Chromium checked. |

## 9. Attendance management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M09.01 | Student attendance | Verified | Registered student marks with draft and finalized states, scoped permissions and finalized totals. API and browser checks. |
| M09.02 | Faculty attendance | Pending | — |
| M09.03 | Staff attendance | Pending | — |
| M09.04 | Period-wise attendance | Verified | Each scheduled session has its own roster snapshot and attendance sheet. API and browser checks. |
| M09.05 | Daily attendance | Pending | — |
| M09.06 | Bulk attendance | Verified | Mark all present in the screen, edit exceptions and save a full session roster atomically. Multi-session imports remain open. |
| M09.07 | QR-based attendance | Pending | — |
| M09.08 | Biometric integration | Pending | — |
| M09.09 | Attendance correction requests | Verified | Request a revised student mark with a reason. Correction history and revised totals preserve the original finalized mark. API and browser checks. |
| M09.10 | Approval workflows | Verified | A versioned attendance-correction template routes the request to independent reviewers. Only final approval changes the effective mark. API and browser checks. |
| M09.11 | Attendance shortage | Verified | A versioned course-offering policy supplies exact attendance thresholds and a shortage filter. Reports distinguish insufficient data and withdrawn students. API and browser checks. |
| M09.12 | Parent notifications | Pending | — |
| M09.13 | Eligibility reports | Verified | A scoped roster report shows finalized counts, the applied policy, the attendance percentage and the eligibility outcome. Approved corrections feed the calculation. API and browser checks. |

## 10. Examination management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M10.01 | Examination configuration | Partial | Internal assessments use an offering, semester date, maximum points and grade bands. Exam series and external and practical exam setup remain open. |
| M10.02 | Examination registration | Pending | — |
| M10.03 | Eligibility | Pending | — |
| M10.04 | Examination fees | Pending | — |
| M10.05 | Hall tickets | Pending | — |
| M10.06 | Seating arrangements | Pending | — |
| M10.07 | Invigilator allocation | Pending | — |
| M10.08 | Question bank | Pending | — |
| M10.09 | Internal assessments | Verified | Scoped offering-based assessment setup, draft roster and published results workspace. API and browser checks. |
| M10.10 | External examinations | Pending | — |
| M10.11 | Practical examinations | Pending | — |
| M10.12 | Marks entry | Partial | Internal assessments support roster snapshots, paged draft scores, absent marks and version checks. External and practical results remain open. |
| M10.13 | Marks verification | Partial | A separate verifier reviews internal marks before approval. Mark authors and the submitter are ineligible. External and practical verification remain open. |
| M10.14 | Moderation | Pending | — |
| M10.15 | Grading | Partial | Internal grade bands and weighted course thresholds compare exact percentages. Examination-series grading and GPA policies remain open. |
| M10.16 | SGPA and CGPA | Pending | — |
| M10.17 | Result approval | Partial | Independent internal and course result approvals use versioned templates and decision history. External and practical approvals remain open. |
| M10.18 | Result publishing | Partial | Authorized staff publish immutable internal registers and course result batches for scoped readers. External and practical results and student self-service remain open. |
| M10.19 | Supplementary examinations | Pending | — |
| M10.20 | Revaluation | Pending | — |
| M10.21 | Malpractice management | Pending | — |
| M10.22 | Transcripts | Pending | — |
| M10.23 | Grade cards | Pending | — |
| M10.24 | Academic certificates | Pending | — |

## 11. Learning management system

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M11.01 | Course content | Pending | — |
| M11.02 | Study materials | Pending | — |
| M11.03 | Assignments | Pending | — |
| M11.04 | Assignment submission | Pending | — |
| M11.05 | Quizzes | Pending | — |
| M11.06 | Online assessments | Pending | — |
| M11.07 | Discussion forums | Pending | — |
| M11.08 | Learning progress | Pending | — |
| M11.09 | Faculty feedback | Pending | — |
| M11.10 | Question banks | Pending | — |
| M11.11 | Rubrics | Pending | — |
| M11.12 | Video learning integration | Pending | — |
| M11.13 | Moodle integration | Pending | — |
| M11.14 | Canvas integration | Pending | — |
| M11.15 | Learning analytics | Pending | — |

## 12. Fee management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M12.01 | Fee structures | Pending | — |
| M12.02 | Fee categories | Pending | — |
| M12.03 | Academic fees | Pending | — |
| M12.04 | Hostel fees | Pending | — |
| M12.05 | Transportation fees | Pending | — |
| M12.06 | Examination fees | Pending | — |
| M12.07 | Instalments | Pending | — |
| M12.08 | Scholarships | Pending | — |
| M12.09 | Discounts | Pending | — |
| M12.10 | Fee waivers | Pending | — |
| M12.11 | Penalties | Pending | — |
| M12.12 | Invoices | Pending | — |
| M12.13 | Online payments | Pending | — |
| M12.14 | Offline payments | Pending | — |
| M12.15 | Receipts | Pending | — |
| M12.16 | Refunds | Pending | — |
| M12.17 | Outstanding balances | Pending | — |
| M12.18 | Payment reconciliation | Pending | — |
| M12.19 | Fee collection reports | Pending | — |
| M12.20 | Financial clearance | Pending | — |

## 13. Enterprise accounting and finance

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M13.01 | Chart of accounts | Pending | — |
| M13.02 | General ledger | Pending | — |
| M13.03 | Double-entry accounting | Pending | — |
| M13.04 | Journal entries | Pending | — |
| M13.05 | Accounts receivable | Pending | — |
| M13.06 | Accounts payable | Pending | — |
| M13.07 | Cash management | Pending | — |
| M13.08 | Bank accounts | Pending | — |
| M13.09 | Bank reconciliation | Pending | — |
| M13.10 | Financial periods | Pending | — |
| M13.11 | Financial year closure | Pending | — |
| M13.12 | Trial balance | Pending | — |
| M13.13 | Profit and loss or income and expenditure | Pending | — |
| M13.14 | Balance sheet | Pending | — |
| M13.15 | Cash flow | Pending | — |
| M13.16 | Cost centers | Pending | — |
| M13.17 | Institution budgets | Pending | — |
| M13.18 | Group budgets | Pending | — |
| M13.19 | Budget approval | Pending | — |
| M13.20 | Expense management | Pending | — |
| M13.21 | Vendor payments | Pending | — |
| M13.22 | Audit schedules | Pending | — |
| M13.23 | Consolidated financial statements | Pending | — |
| M13.24 | Applicable tax configurations | Pending | — |

## 14. HR and employee management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M14.01 | Manpower planning | Pending | — |
| M14.02 | Recruitment requests | Pending | — |
| M14.03 | Job vacancies | Pending | — |
| M14.04 | Candidate management | Pending | — |
| M14.05 | Interview scheduling | Pending | — |
| M14.06 | Offer letters | Pending | — |
| M14.07 | Employee onboarding | Pending | — |
| M14.08 | Employee profiles | Pending | — |
| M14.09 | Employment history | Pending | — |
| M14.10 | Faculty qualifications | Pending | — |
| M14.11 | Designations | Pending | — |
| M14.12 | Transfers | Pending | — |
| M14.13 | Promotions | Pending | — |
| M14.14 | Leave policies | Pending | — |
| M14.15 | Attendance | Pending | — |
| M14.16 | Performance appraisal | Pending | — |
| M14.17 | Training | Pending | — |
| M14.18 | Disciplinary management | Pending | — |
| M14.19 | Employee separation | Pending | — |
| M14.20 | Experience certificates | Pending | — |
| M14.21 | Relieving letters | Pending | — |

## 15. Payroll management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M15.01 | Salary structures | Pending | — |
| M15.02 | Earnings | Pending | — |
| M15.03 | Deductions | Pending | — |
| M15.04 | Allowances | Pending | — |
| M15.05 | Overtime | Pending | — |
| M15.06 | Loss of pay | Pending | — |
| M15.07 | Loans | Pending | — |
| M15.08 | Advances | Pending | — |
| M15.09 | Arrears | Pending | — |
| M15.10 | Bonus | Pending | — |
| M15.11 | PF | Pending | — |
| M15.12 | ESI | Pending | — |
| M15.13 | Professional tax | Pending | — |
| M15.14 | TDS | Pending | — |
| M15.15 | Payroll processing | Pending | — |
| M15.16 | Payroll approval | Pending | — |
| M15.17 | Payslip generation | Pending | — |
| M15.18 | Bank payment exports | Pending | — |
| M15.19 | Payroll accounting | Pending | — |
| M15.20 | Full and final settlement | Pending | — |
| M15.21 | Statutory reports | Pending | — |

## 16. Library management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M16.01 | Book catalogue | Pending | — |
| M16.02 | ISBN management | Pending | — |
| M16.03 | Authors and publishers | Pending | — |
| M16.04 | Book accession | Pending | — |
| M16.05 | Physical copies | Pending | — |
| M16.06 | Membership | Pending | — |
| M16.07 | Book issue | Pending | — |
| M16.08 | Book return | Pending | — |
| M16.09 | Renewal | Pending | — |
| M16.10 | Reservation | Pending | — |
| M16.11 | Fines | Pending | — |
| M16.12 | Lost books | Pending | — |
| M16.13 | Digital resources | Pending | — |
| M16.14 | Journal subscriptions | Pending | — |
| M16.15 | Stock verification | Pending | — |
| M16.16 | Library analytics | Pending | — |

## 17. Hostel management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M17.01 | Hostel buildings | Pending | — |
| M17.02 | Room types | Pending | — |
| M17.03 | Rooms | Pending | — |
| M17.04 | Beds | Pending | — |
| M17.05 | Student allocation | Pending | — |
| M17.06 | Room transfers | Pending | — |
| M17.07 | Hostel fees | Pending | — |
| M17.08 | Mess management | Pending | — |
| M17.09 | Visitor management | Pending | — |
| M17.10 | Hostel attendance | Pending | — |
| M17.11 | Leave and outing requests | Pending | — |
| M17.12 | Maintenance | Pending | — |
| M17.13 | Complaints | Pending | — |
| M17.14 | Hostel occupancy reports | Pending | — |

## 18. Transportation management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M18.01 | Vehicle management | Pending | — |
| M18.02 | Driver management | Pending | — |
| M18.03 | Routes | Pending | — |
| M18.04 | Stops | Pending | — |
| M18.05 | Student allocation | Pending | — |
| M18.06 | Employee allocation | Pending | — |
| M18.07 | Transport fees | Pending | — |
| M18.08 | Vehicle maintenance | Pending | — |
| M18.09 | Fuel management | Pending | — |
| M18.10 | GPS integration | Pending | — |
| M18.11 | Trip tracking | Pending | — |
| M18.12 | Transportation safety | Pending | — |
| M18.13 | Route profitability and cost reporting | Pending | — |

## 19. Procurement management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M19.01 | Purchase requisitions | Pending | — |
| M19.02 | Approval workflows | Pending | — |
| M19.03 | Vendor registration | Pending | — |
| M19.04 | Request for quotations | Pending | — |
| M19.05 | Quotation comparison | Pending | — |
| M19.06 | Purchase orders | Pending | — |
| M19.07 | Goods receipts | Pending | — |
| M19.08 | Quality inspection | Pending | — |
| M19.09 | Vendor invoices | Pending | — |
| M19.10 | Three-way matching | Pending | — |
| M19.11 | Purchase returns | Pending | — |
| M19.12 | Vendor payments | Pending | — |
| M19.13 | Procurement analytics | Pending | — |

## 20. Inventory management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M20.01 | Item master | Pending | — |
| M20.02 | Categories | Pending | — |
| M20.03 | Units of measurement | Pending | — |
| M20.04 | Warehouses | Pending | — |
| M20.05 | Stock receipts | Pending | — |
| M20.06 | Stock issues | Pending | — |
| M20.07 | Stock transfers | Pending | — |
| M20.08 | Stock adjustments | Pending | — |
| M20.09 | Batch tracking | Pending | — |
| M20.10 | Expiry tracking | Pending | — |
| M20.11 | Reorder levels | Pending | — |
| M20.12 | Stock valuation | Pending | — |
| M20.13 | Physical stock verification | Pending | — |

## 21. Asset and facilities management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M21.01 | Asset register | Pending | — |
| M21.02 | Asset allocation | Pending | — |
| M21.03 | Asset tagging | Pending | — |
| M21.04 | Asset transfers | Pending | — |
| M21.05 | Depreciation | Pending | — |
| M21.06 | Preventive maintenance | Pending | — |
| M21.07 | Corrective maintenance | Pending | — |
| M21.08 | AMC management | Pending | — |
| M21.09 | Warranty management | Pending | — |
| M21.10 | Asset disposal | Pending | — |
| M21.11 | Classroom booking | Pending | — |
| M21.12 | Laboratory booking | Pending | — |
| M21.13 | Facility maintenance | Pending | — |

## 22. Research management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M22.01 | Research projects | Pending | — |
| M22.02 | Research proposals | Pending | — |
| M22.03 | Research grants | Pending | — |
| M22.04 | Funding agencies | Pending | — |
| M22.05 | Grant approvals | Pending | — |
| M22.06 | Grant utilization | Pending | — |
| M22.07 | Publications | Pending | — |
| M22.08 | Patents | Pending | — |
| M22.09 | Research scholars | Pending | — |
| M22.10 | Research supervision | Pending | — |
| M22.11 | Research ethics approvals | Pending | — |
| M22.12 | Research performance analytics | Pending | — |

## 23. Training and placement management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M23.01 | Company registration | Pending | — |
| M23.02 | Placement drives | Pending | — |
| M23.03 | Job opportunities | Pending | — |
| M23.04 | Student eligibility | Pending | — |
| M23.05 | Student applications | Pending | — |
| M23.06 | Interview schedules | Pending | — |
| M23.07 | Assessments | Pending | — |
| M23.08 | Offers | Pending | — |
| M23.09 | Internship management | Pending | — |
| M23.10 | Training programs | Pending | — |
| M23.11 | Placement statistics | Pending | — |
| M23.12 | Employer feedback | Pending | — |

## 24. Accreditation and quality assurance

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M24.01 | IQAC management | Pending | — |
| M24.02 | Outcome-Based Education | Pending | — |
| M24.03 | Course Outcomes | Pending | — |
| M24.04 | Program Outcomes | Pending | — |
| M24.05 | Program Specific Outcomes | Pending | — |
| M24.06 | CO-PO mapping | Pending | — |
| M24.07 | Attainment calculations | Pending | — |
| M24.08 | Curriculum quality | Pending | — |
| M24.09 | Academic audits | Pending | — |
| M24.10 | Corrective actions | Pending | — |
| M24.11 | Continuous improvement | Pending | — |
| M24.12 | NBA evidence management | Pending | — |
| M24.13 | NAAC evidence management | Pending | — |
| M24.14 | NIRF data collection | Pending | — |
| M24.15 | Institutional performance indicators | Pending | — |
| M24.16 | Accreditation reports | Pending | — |

## 25. Alumni management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M25.01 | Alumni registration | Partial | Authorized staff register graduates from reviewed awards. Alumni self-registration and legacy alumni intake remain open. |
| M25.02 | Alumni directory | Verified | Staff can search and page the scoped alumni directory by institution, award year and record status. Archive and restore preserve history. |
| M25.03 | Alumni networking | Pending | — |
| M25.04 | Events | Pending | — |
| M25.05 | Mentoring | Pending | — |
| M25.06 | Donations | Pending | — |
| M25.07 | Alumni employment details | Verified | Authorized staff maintain current employer, position and location. The directory can find employer records. Changes are versioned and audited. |
| M25.08 | Alumni surveys | Pending | — |
| M25.09 | Alumni engagement reports | Pending | — |

## 26. Student welfare and grievances

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M26.01 | Grievance submission | Pending | — |
| M26.02 | Confidential grievances | Pending | — |
| M26.03 | Assignment | Pending | — |
| M26.04 | Investigation | Pending | — |
| M26.05 | Resolution | Pending | — |
| M26.06 | Escalation | Pending | — |
| M26.07 | Counselling | Pending | — |
| M26.08 | Mentoring | Pending | — |
| M26.09 | Student disciplinary cases | Pending | — |
| M26.10 | Student welfare programs | Pending | — |
| M26.11 | Anti-ragging complaint workflows | Pending | — |
| M26.12 | Committee management | Pending | — |

## 27. Health, safety and security

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M27.01 | Campus clinic | Pending | — |
| M27.02 | Medical appointments | Pending | — |
| M27.03 | Emergency incidents | Pending | — |
| M27.04 | Safety inspections | Pending | — |
| M27.05 | Incident reporting | Pending | — |
| M27.06 | Visitor passes | Pending | — |
| M27.07 | Security incidents | Pending | — |
| M27.08 | Emergency notifications | Pending | — |
| M27.09 | Compliance checklists | Pending | — |

## 28. Front office management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M28.01 | Reception | Pending | — |
| M28.02 | Visitors | Pending | — |
| M28.03 | Appointment scheduling | Pending | — |
| M28.04 | Enquiry handling | Pending | — |
| M28.05 | Incoming correspondence | Pending | — |
| M28.06 | Outgoing correspondence | Pending | — |
| M28.07 | Telephone directory | Pending | — |
| M28.08 | Visitor badges | Pending | — |
| M28.09 | Document dispatch | Pending | — |
| M28.10 | Service requests | Pending | — |

## 29. Communication and notifications

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M29.01 | Email | Pending | — |
| M29.02 | SMS | Pending | — |
| M29.03 | WhatsApp integration where authorized | Pending | — |
| M29.04 | Push notifications | Pending | — |
| M29.05 | In-app notifications | Pending | — |
| M29.06 | Announcements | Pending | — |
| M29.07 | Notification preferences | Pending | — |
| M29.08 | Templates | Pending | — |
| M29.09 | Scheduled notifications | Pending | — |
| M29.10 | Delivery tracking | Pending | — |
| M29.11 | Retries | Pending | — |
| M29.12 | Dead-letter handling | Pending | — |
| M29.13 | Duplicate prevention | Pending | — |
| M29.14 | Notification history | Pending | — |

## 30. Document management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M30.01 | Document upload | Pending | — |
| M30.02 | Document categories | Pending | — |
| M30.03 | Version control | Pending | — |
| M30.04 | Metadata | Pending | — |
| M30.05 | Approval | Pending | — |
| M30.06 | Secure downloads | Pending | — |
| M30.07 | Digital certificates | Pending | — |
| M30.08 | QR verification | Pending | — |
| M30.09 | Document templates | Pending | — |
| M30.10 | PDF generation | Pending | — |
| M30.11 | Document expiration | Pending | — |
| M30.12 | Retention policies | Pending | — |
| M30.13 | Tenant-specific storage | Pending | — |
| M30.14 | Malware scanning integration | Pending | — |

## 31. Event and extracurricular management

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M31.01 | Campus events | Pending | — |
| M31.02 | Conferences | Pending | — |
| M31.03 | Seminars | Pending | — |
| M31.04 | Workshops | Pending | — |
| M31.05 | Sports | Pending | — |
| M31.06 | Cultural events | Pending | — |
| M31.07 | Student clubs | Pending | — |
| M31.08 | Event registrations | Pending | — |
| M31.09 | Event approvals | Pending | — |
| M31.10 | Participation certificates | Pending | — |
| M31.11 | Event expenses | Pending | — |
| M31.12 | Attendance tracking | Pending | — |

## 32. Service desk

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M32.01 | Support tickets | Pending | — |
| M32.02 | Categories | Pending | — |
| M32.03 | Priorities | Pending | — |
| M32.04 | SLA | Pending | — |
| M32.05 | Assignment | Pending | — |
| M32.06 | Escalation | Pending | — |
| M32.07 | Knowledge base | Pending | — |
| M32.08 | Resolution history | Pending | — |
| M32.09 | Customer feedback | Pending | — |
| M32.10 | Support analytics | Pending | — |

## 33. Integration hub

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M33.01 | Razorpay and other payment gateways | Pending | — |
| M33.02 | Banking systems | Pending | — |
| M33.03 | Microsoft Entra ID | Pending | — |
| M33.04 | Google Workspace | Pending | — |
| M33.05 | Enterprise SSO | Partial | OIDC verification and S256 PKCE with a Keycloak OTP smoke test. Institution IdP configuration and acceptance remain open. |
| M33.06 | Biometric systems | Pending | — |
| M33.07 | SMS gateways | Pending | — |
| M33.08 | Email providers | Pending | — |
| M33.09 | WhatsApp Business | Pending | — |
| M33.10 | Moodle | Pending | — |
| M33.11 | Canvas | Pending | — |
| M33.12 | DigiLocker | Pending | — |
| M33.13 | Academic Bank of Credits | Pending | — |
| M33.14 | Government education platforms | Pending | — |
| M33.15 | Accounting software | Pending | — |
| M33.16 | GPS platforms | Pending | — |
| M33.17 | Digital signature providers | Pending | — |

## 34. Reports and business intelligence

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M34.01 | Group executive dashboard | Partial | Scoped registry and operations counts with recent activity. Executive KPI and report portfolio remain open. |
| M34.02 | Chairman dashboard | Pending | — |
| M34.03 | Principal dashboard | Pending | — |
| M34.04 | Academic dashboard | Pending | — |
| M34.05 | Admissions dashboard | Partial | Scoped application pipeline and counts. Funnel metrics remain open. |
| M34.06 | Finance dashboard | Pending | — |
| M34.07 | HR dashboard | Pending | — |
| M34.08 | Examination dashboard | Pending | — |
| M34.09 | Placement dashboard | Pending | — |
| M34.10 | Accreditation dashboard | Pending | — |
| M34.11 | Student dashboard | Pending | — |
| M34.12 | Faculty dashboard | Pending | — |
| M34.13 | Parent dashboard | Pending | — |
| M34.14 | Configurable KPI widgets | Pending | — |
| M34.15 | Drill-down reports | Pending | — |
| M34.16 | Institution comparison | Pending | — |
| M34.17 | Campus comparison | Pending | — |
| M34.18 | Department comparison | Pending | — |
| M34.19 | Date filtering | Pending | — |
| M34.20 | Academic-year filtering | Partial | Student academic history can filter course records by academic year. The shared reporting portfolio remains open. |
| M34.21 | Excel export | Pending | — |
| M34.22 | PDF export | Pending | — |
| M34.23 | CSV export | Partial | Privileged staff can export all matching course history rows to CSV. Export across other report families remains open. |
| M34.24 | Scheduled reports | Pending | — |
| M34.25 | Report subscriptions | Pending | — |
| M34.26 | Custom report designer | Pending | — |
| M34.27 | Use actual database data for dashboards | Pending | — |

## 35. Data migration

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M35.01 | Excel imports | Pending | — |
| M35.02 | CSV imports | Pending | — |
| M35.03 | PostgreSQL imports | Pending | — |
| M35.04 | SQL Server integration | Pending | — |
| M35.05 | MySQL integration | Pending | — |
| M35.06 | Source-to-target mapping | Pending | — |
| M35.07 | Field transformations | Pending | — |
| M35.08 | Duplicate detection | Pending | — |
| M35.09 | Data validation | Pending | — |
| M35.10 | Staging tables | Pending | — |
| M35.11 | Error reports | Pending | — |
| M35.12 | Migration previews | Pending | — |
| M35.13 | Reconciliation | Pending | — |
| M35.14 | Migration history | Pending | — |
| M35.15 | Controlled rollback | Pending | — |
| M35.16 | Incremental migration where required | Pending | — |

## 36. Mobile and self-service portals

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M36.01 | Students | Pending | — |
| M36.02 | Parents | Pending | — |
| M36.03 | Faculty | Pending | — |
| M36.04 | Staff | Partial | Responsive administration workspace for officers and reviewers. Broader staff self-service and mobile app remain open. |
| M36.05 | Institution management | Partial | Responsive institution-scoped workspace. Full portal coverage remains open. |
| M36.06 | Group management | Partial | Responsive group workspace. Full portal coverage remains open. |

## 37. AI and intelligent automation

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M37.01 | Institutional knowledge assistant | Pending | — |
| M37.02 | Natural-language report queries | Pending | — |
| M37.03 | Academic performance analysis | Pending | — |
| M37.04 | Student risk indicators | Pending | — |
| M37.05 | Attendance insights | Pending | — |
| M37.06 | Admission forecasting | Pending | — |
| M37.07 | Financial trend analysis | Pending | — |
| M37.08 | Document summarization | Pending | — |
| M37.09 | Support assistant | Pending | — |
| M37.10 | Management insights | Pending | — |

## 38. System configuration and administration

| ID | Requirement | Status | Milestone evidence or gap |
| --- | --- | --- | --- |
| M38.01 | Master data management | Partial | Organization registry and role catalogs. Other master data remains open. |
| M38.02 | Feature flags | Pending | — |
| M38.03 | Custom fields | Pending | — |
| M38.04 | Configurable forms | Pending | — |
| M38.05 | Number sequences | Pending | — |
| M38.06 | Date and currency formats | Pending | — |
| M38.07 | Localization | Partial | Translation infrastructure with an initial English locale. |
| M38.08 | Notification templates | Pending | — |
| M38.09 | Document templates | Pending | — |
| M38.10 | Academic policies | Pending | — |
| M38.11 | Financial policies | Pending | — |
| M38.12 | Workflow configuration | Partial | Sequential template creation and revisions. Parallel, conditional and delegated routing remain open. |
| M38.13 | Branding | Pending | — |
| M38.14 | Integration credentials | Pending | — |
| M38.15 | Maintenance mode | Pending | — |
| M38.16 | Backup configuration | Pending | — |
| M38.17 | System health | Partial | Database health API and container health checks. Operator dashboard and metrics remain open. |
| M38.18 | Audit configuration | Partial | Tenant audit history and integrity verification. Retention and external anchoring remain open. |

## Cross-cutting requirements

| Area | Evidence | Open acceptance criteria |
| --- | --- | --- |
| Tenant isolation | Scoped directory and role tests and PostgreSQL RLS on tenant business tables | RLS coverage for remaining domains, offboarding, retention, custom branding and subscriptions |
| Identity | Local session and signed OIDC verification tests | Live provider federation, default authority catalog, ABAC, recovery and lifecycle |
| Governance | Versioned sequential review, history and independent reviewer checks | Delegation, financial limits, conditional/parallel routing, SLAs and notifying workers |
| Audit | Per-group chain, append-only trigger, transactional writes and verification | External anchoring, privacy retention and security event operations |
| Reporting | Database-driven counts and lists, scoped search and drill-in navigation | Configurable KPI, scheduled reporting and exports |
| Delivery | Release OCI image, migration job, database preflight, HTTPS Compose, AWS Terraform and a GitHub ECR release workflow | Target-account staging, production rollout, Redis, message broker, outbox and workers |
| QA | SQLite/PostgreSQL, API, migrations, Vitest and Chromium E2E coverage | Load tests, recovery exercises, SonarQube and full security/accessibility acceptance |

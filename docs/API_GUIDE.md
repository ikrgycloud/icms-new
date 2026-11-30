# API guide

The native API serves OpenAPI at `/openapi.json` and interactive documentation at `/docs`. The browser uses same-origin `/api/v1` requests. `GET /health` checks database connectivity.

| Route under /api/v1 | Purpose |
| --- | --- |
| `GET /auth/config` | Enabled provider and public OIDC client settings |
| `GET, POST, DELETE /auth/session` | Read identity, sign in locally, or revoke a local session |
| `GET /groups`, `POST /platform/groups` | List allowed groups or provision a group |
| `PATCH /platform/groups/{id}`, `POST /platform/groups/{id}/administrators` | Manage group status and provision a group administrator |
| `GET /groups/{id}/overview` | Counts and activity in the active scope |
| `GET, POST /groups/{id}/directory/{kind}`, `PATCH .../{record_id}` | Browse and edit directory and academic records |
| `/groups/{id}/access` | Read role registry and manage accounts and assignments |
| `/groups/{id}/approvals` | Read requests, publish templates, submit and decide |
| `/groups/{id}/admissions` | List or create cases, edit drafts, transition and enrol |
| `GET /groups/{id}/admissions/section-choices` | Find active sections at an authorized institution for initial placement |
| `GET /groups/{id}/students` | Search and page through scoped student records |
| `GET /groups/{id}/teaching/choices/{kind}`, `GET .../catalog` | Find regulations, sections and active program courses |
| `GET, POST /groups/{id}/teaching/curricula` | List or publish curriculum versions for a regulation |
| `GET /groups/{id}/teaching/equivalency-catalog` | Search prior courses within the planner's institutional scope for a regulation |
| `GET /groups/{id}/teaching/sections/{section_id}/curricula`, `GET .../offerings` | Find available curricula and existing course offerings for a section |
| `POST /groups/{id}/teaching/offerings`, `PATCH .../{offering_id}` | Create an offering or edit its capacity and registration status |
| `GET /groups/{id}/teaching/offerings/{offering_id}/registrations`, `GET .../students` | Read the roster and find eligible students |
| `PUT /groups/{id}/teaching/offerings/{offering_id}/registrations/{student_id}` | Register or withdraw a student |
| `GET /groups/{id}/academic-calendars/years`, `GET, POST .../years/{year_id}` | Find in-scope years, read a calendar or publish a new revision |
| `GET /groups/{id}/academic-calendars/sections/{section_id}` | Read entries from the current calendar that intersect the section's semester |
| `GET /groups/{id}/faculty/departments`, `GET, POST /groups/{id}/faculty`, `PATCH .../{faculty_id}` | Find departments and maintain the scoped faculty directory |
| `GET, POST /groups/{id}/faculty/offerings/{offering_id}`, `GET .../choices` | Read and allocate lead instructors or co-instructors for course dates |
| `POST /groups/{id}/faculty/offerings/{offering_id}/{allocation_id}/end`, `POST .../cancel` | End or cancel an allocation with a reason while preserving past teaching |
| `GET, POST /groups/{id}/faculty/{faculty_id}/planning`, `GET .../workload` | Read or publish availability rules and report teaching minutes for a week |
| `GET /groups/{id}/timetable/sections/{section_id}/sessions`, `GET .../rooms` | Read section sessions and find its active campus rooms |
| `POST /groups/{id}/timetable/sessions`, `PATCH .../{session_id}`, `POST .../{session_id}/cancel` | Schedule, reschedule or cancel a session |
| `GET, PUT /groups/{id}/timetable/sessions/{session_id}/attendance` | Read or save one sheet for a teaching period |
| `GET, POST /groups/{id}/timetable/sessions/{session_id}/attendance-corrections` | Browse or request a correction to a finalized student's mark |
| `GET /groups/{id}/timetable/offerings/{offering_id}/attendance-summary` | Read student totals from finalized sessions |
| `PUT /groups/{id}/timetable/offerings/{offering_id}/attendance-policy` | Configure the minimum percentage and whether late and excused marks count |
| `GET /groups/{id}/timetable/offerings/{offering_id}/attendance-eligibility` | Report the outcome for each roster member using the applied policy and finalized marks |
| `GET, POST /groups/{id}/assessments/offerings/{offering_id}` | List or create internal assessments for a course offering |
| `GET, PATCH /groups/{id}/assessments/{assessment_id}` | Read assessment details or edit a draft |
| `GET, PATCH /groups/{id}/assessments/{assessment_id}/marks` | Page through a marks register and its totals or update selected draft marks |
| `POST /groups/{id}/assessments/{assessment_id}/submit`, `POST .../publish` | Submit a complete marks register to review or publish approved results |
| `GET /groups/{id}/course-results/offerings/{offering_id}`, `GET .../components` | List prior course result batches or eligible published components |
| `POST /groups/{id}/course-results/offerings/{offering_id}/preview`, `POST .../submit` | Preview the weighted rule or submit the current preview for approval |
| `GET /groups/{id}/course-results/{batch_id}`, `POST .../publish` | Read the batch report or publish approved outcomes and credits |
| `GET /groups/{id}/progression/sections`, `GET .../{section_id}/destinations` | Find source and later destination sections in scope |
| `GET, PUT /groups/{id}/progression/sections/{section_id}/policy` | View or version the source regulation's progression rules |
| `GET, PUT /groups/{id}/progression/sections/{section_id}/capacity` | View assigned students and available seats, or update the scoped limit using its current version |
| `POST /groups/{id}/progression/sections/{section_id}/preview`, `GET, POST .../rollovers` | Preview eligibility or list and submit a frozen rollover |
| `GET /groups/{id}/progression/rollovers/{rollover_id}`, `POST .../apply`, `POST .../reversals`, `POST .../reverse` | Reconcile, apply or reverse a reviewed rollover |
| `GET /groups/{id}/progression/students/{student_id}/history` | Browse the student's applied placements and reversals |
| `GET /groups/{id}/students/{student_id}/standing` | Read current standing, available transitions and paged history |
| `POST /groups/{id}/students/{student_id}/standing/requests`, `POST .../requests/{change_id}/apply` | Request a standing change or apply it after independent approval |
| `GET, PATCH /groups/{id}/students/{student_id}/profile` | Read protected details and update selected personal fields |
| `POST /groups/{id}/students/{student_id}/profile/contacts`, `PUT, DELETE .../contacts/{contact_id}` | Add, update or remove a guardian or emergency contact |
| `GET /groups/{id}/students/{student_id}/academic-history`, `GET .../years`, `GET .../placements` | Read coursework, published results, year choices and applied placement history |
| `POST /groups/{id}/students/{student_id}/academic-history/export` | Download the matching course rows as an audited CSV |
| `GET /groups/{id}/students/{student_id}/graduation`, `GET .../curricula`, `PUT .../policy` | Read eligibility and award history or configure the student's regulation policy |
| `POST /groups/{id}/students/{student_id}/graduation/requests`, `POST .../requests/{request_id}/award` | Submit a graduation for review or award it after approval |
| `GET /groups/{id}/alumni`, `GET, PUT, PATCH /groups/{id}/alumni/{student_id}` | Browse alumni, view a graduate's record, convert an awarded graduate or update contact, employment and archive status |
| `GET, POST /groups/{id}/students/{student_id}/id-cards`, `POST .../id-cards/revoke` | Read the card register, issue a card or revoke the chosen number |
| `POST /groups/{id}/student-cards/verify` | Verify a card number within the active role's institution or group |
| `GET /groups/{id}/students/{student_id}/placement`, `GET .../destinations` | Read current placement, hold reasons, history and eligible destinations |
| `POST /groups/{id}/students/{student_id}/placement/requests`, `POST .../requests/{change_id}/apply`, `POST .../close` | Request, apply or close a reviewed placement change |
| `GET /groups/{id}/audit`, `POST /groups/{id}/audit/verify` | Browse and verify the ledger |

Use `X-ICMS-Grant` with an assignment ID returned by the session endpoint to select a role. Omit it to use the first active assignment. In OIDC mode send `Authorization: Bearer <access-token>`. Local API clients keep the session cookie and set `Origin` to the application origin when mutating. Most paged lists accept `q` and `offset`. The audit ledger pages using the `next_before` cursor.

A v1 error includes `error.message` and `error.request_id`. Validation errors include field paths and error codes. A `409` on a versioned resource means the client must reload or resolve a data conflict before retrying. Missing or out-of-scope objects use `404`. The `X-Request-ID` response header correlates API requests with application and audit records.

Curriculum publication uses `expected_version`, with zero for the first version. Each course can include `prerequisite_course_ids` that point to other courses in the same version. Duplicate prerequisites and cycles are rejected. An offering references one published curriculum and one of its courses, and returns the applicable prerequisites with their published course codes and names. Registration uses an idempotent `registered` boolean and enforces the offering's capacity and state, the student's section and standing, and published passing results for every prerequisite in the same group and institution. The eligible-student lookup applies the same prerequisite rule.

An optional `elective_baskets` list on curriculum publication accepts a name, `course_ids`, `maximum_per_section` and `minimum_passes` per basket. Assign at least two elective courses to each basket and use a course in at most one basket. The eligible-student lookup and registration writes use the published active-choice limit within the offering's section. Graduation eligibility and reviewed awards report the number of distinct published passes against each basket minimum in the policy's curriculum.

An optional `equivalencies` list accepts a `source_course_id` outside the version and a `target_course_id` in the version. The prior course must be in the same institution and within the planner's scope. Each source has one target per version. Registration checks a published pass for each prerequisite or one of its published equivalents. Graduation evidence includes the original result batch and course identifiers for an accepted equivalent.

Session times use `HH:MM` in the campus local clock. Dates must fall in the section's semester. Room and section bookings may share a boundary minute. An attendance save includes the session version and one mark per roster member. The first save snapshots the roster. Send `finalize: true` to finalize the sheet. The four marks are `present`, `late`, `absent` and `excused`.

An attendance correction supplies `student_id`, `expected_mark`, `requested_mark` and `reason`. Submit to a finalized session with an `attendance-correction` approval template. A mark can have one pending correction at a time. Record reviewer decisions via the approvals API. Final approval updates the mark used in the sheet and summary, while the original mark and prior requests remain in history.

Configure attendance policy with `version`, `minimum_percent`, `late_as_present` and `excused_in_total`. Version zero creates the policy. The eligibility report compares the unrounded ratio with the threshold and displays the percentage to two decimals. Pass `shortages_only=true` to see active registrations below the threshold. Rows without counted sessions have a null percentage.

Publish an academic calendar with `expected_version` and `entries`. Version zero creates the first publication. Each entry includes `kind`, `title`, `starts_on`, `ends_on` and optional `notes`. Kinds are `event`, `holiday`, `milestone`, `registration` and `examination`. Use `version` on the year read endpoint to inspect a specific published revision. A holiday conflicts with any uncancelled teaching session in the academic year on the covered dates. A successful publication applies its holiday ranges to scheduling and rescheduling.

Rooms accept `room_kind` and `room_capacity`. A laboratory requires a capacity. Timetable writes accept `session_kind` of `lecture` or `laboratory`, optionally filtering the section's rooms and session list by that value. A practical session requires a laboratory, and configured seat limits must fit the offering capacity. Future bookings constrain reductions in room capacity and changes to the lab type.

Faculty records use an institution-unique `staff_number` and a home department. Allocate with `faculty_id`, `role`, `starts_on` and `ends_on` within the offering's semester. Roles are `lead` and `assistant`. A date can have one lead for the offering and one allocation per faculty member. The timetable checks the instructors effective on each date when booking and when applying a new allocation to existing sessions.

Faculty planning accepts `expected_version`, optional `weekly_minutes_limit`, `weekly_windows` and `unavailable_dates`. Weekday numbers begin at zero for Monday. Plan times use the campus local clock. Unavailable ranges use inclusive dates. The new version takes effect on publication and must accommodate existing future teaching. The optional `week_of` in workload selects a date within the reporting week. Booked minutes include finalized sessions.

Internal assessment setup takes `title`, `assessment_date`, `max_points` and `grade_bands`. A band has a unique `label`, a distinct `minimum_percent` and a `passing` flag. Include a zero-percent band. Points and percentages use two decimal places. Grading compares the unrounded ratio against the configured cutoffs. Absences carry no points or grade.

Send the current `version` with all edits, submissions and publication requests. A marks patch updates selected `student_id` rows using `status` and `points`. The first successful patch freezes the active offering roster. Review requires a score or confirmed absence for each roster member. Use the linked `assessment-results` approval request for verification and approval. A repeated publication request with the original publication version returns the saved result. Published-only access uses `assessment.results`.

Course result policy supplies `components` with `assessment_id` and `weight`, plus `pass_percent` and the optional `absence_as_zero` flag. Weights must total 100%. A missing component leaves the result incomplete. Submit the policy with its `preview_token` so a roster or rule change triggers a new preview. Use the linked `course-completion` request for approval and its current version to publish the frozen batch. The `credits` values are earned when the batch is published.

Progression policy version zero creates the rule. Choose term or cumulative credits, a failed-course limit and optional published result and attendance gates. Preview with `target_section_id` and any permitted `exceptions` containing a student ID and reason. Submit the preview token to freeze its roster and rule, then decide the linked `academic-rollover` approval. Apply with the current approval version. Request a reversal with a reason, obtain approval under `rollover-reversal`, and apply with that reversal ID and its current version.

The first section capacity update sends `version: 0`. A null `capacity` leaves the section unlimited. Enrollment rejects a full section. Rollover preview includes `destination_capacity`. Submission, application and reversal check the actual seats when they run.

Student lists accept a `standing` filter. A standing request sends `current_version` from the student record, an available `action` and a `reason`. After independent approval under `student-standing`, send the approval's `version` to apply the request. A retry returns the existing outcome.

The profile version starts at zero for enrolled students without edits. Send the latest `version` on profile and contact writes. Use the query parameter for contact deletion. A profile patch accepts explicit null values to clear optional fields. An emergency contact needs a phone number. Guardians need a phone number or email. At most one contact per kind is primary.

Academic history and its CSV export accept `q`, `year_id` and `outcome`. The history and placement views accept `offset`. The course history totals use the matching rows across pages and count the highest published earned credits once for each course.

A graduation policy version of zero creates the regulation's rule. Request graduation using the current `policy_version` and an `award_date` from enrollment through the current UTC date. Required courses must have published passing outcomes by that date and the cumulative credits must meet the configured minimum. Award with the current approved request version. A valid retry returns the original award.

The alumni directory accepts `q`, `institution`, `graduation_year`, `status` and `offset`. An awarded graduate without an alumni record returns null on the detail endpoint. `PUT` creates the record once; `PATCH` uses its current `version`. Privileged detail access includes contact email. Directory rows contain the qualification and employment summary.

An ID card issue takes `valid_until`, inclusive in UTC. An exact retry returns the existing valid card. Revocation takes the stored `number` as a query parameter and a `reason` in the request. The verify endpoint accepts the printed number with or without spaces and hyphens. Staff with verification access receive validity and the printed identity fields.

A placement request sends the displayed `source_section_id` and `source_movement_id`, the proposed `target_section_id` and a `reason`. Null source fields identify an unassigned student. Apply the reviewed request with the current approval `version`. A registrar can close an approved request prior to application by supplying its version and a reason.

When the placement report includes `available_readmission_id`, use it as `readmission_id` for destination lookup and submission to request a later semester. An applied placement consumes that readmission. A subsequent change to academic standing invalidates an unexecuted request linked to an earlier readmission.

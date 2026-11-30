# Role and permission matrix

| Permission or policy | Platform administrator | Group administrator | Custom role |
| --- | --- | --- | --- |
| Provision and suspend groups, create group administrator | Yes | — | — |
| Read directory and counts | Platform group list | Own group | `directory.read` within assigned scope |
| Create and edit directory | Platform group only | Own group | `directory.write` within assigned scope |
| Suspend an organization | Group level | Descendants | `directory.write` at an ancestor |
| Create accounts, roles and assignments | Initial administrators | Own group | `access.manage` at group scope, with delegation limited to the actor's permissions |
| Suspend or reactivate group members | — | Yes | — |
| Read audit ledger and verify | — | Own group | `audit.read` at group scope |
| Publish approval templates | — | Own group | `approval.configure` at group scope |
| Read, submit and decide institutional requests | — | Own group | Corresponding `approval.*` at group or institution scope |
| Read or operate admissions | — | Own group | `admissions.read` or `admissions.write` at group or institution scope |
| Read student records | — | Own group | `student.read` at group or institution scope |
| Read curriculum, offerings and timetable | — | Own group | `academic.read` within assigned scope |
| Publish curriculum and create or manage offerings | — | Own group | `academic.plan` within assigned scope |
| Read course rosters, register and withdraw students | — | Own group | `academic.register` within assigned scope |
| Schedule, reschedule and cancel teaching sessions | — | Own group | `academic.schedule` within assigned scope |
| Read attendance sheets, course totals and eligibility reports | — | Own group | `attendance.read` within assigned scope |
| Save and finalize attendance sheets | — | Own group | `attendance.record` within assigned scope |
| Configure offering-level attendance policy | — | Own group | `attendance.policy` within assigned scope |
| Request a finalized attendance correction | — | Own group | `attendance.record` and `approval.submit` at group or institution scope |
| Decide an attendance correction | — | Own group when eligible | `attendance.read`, `approval.read` and `approval.decide` at group or institution scope and any role required by the stage |
| Read assessment drafts, reviews and results | — | Own group | `assessment.read` within assigned scope |
| Read published results | — | Own group | `assessment.results` within assigned scope |
| Set up internal assessments | — | Own group | `assessment.manage` within assigned scope |
| Enter assessment marks | — | Own group | `assessment.mark` within assigned scope |
| Submit an internal result review | — | Own group | `assessment.manage` and `approval.submit` at group or institution scope |
| Verify assessment marks | — | Own group when eligible | `assessment.read`, `assessment.verify`, `approval.read` and `approval.decide` at group or institution scope |
| Approve verified results | — | Own group when eligible | `assessment.read`, `approval.read` and `approval.decide` at group or institution scope and any stage role |
| Publish approved results | — | Own group | `assessment.publish` within assigned scope |
| Prepare and submit a weighted course result batch | — | Own group | `assessment.manage` to preview. Submission also requires `approval.submit` at group or institution scope. |
| Review or publish course completion and credits | — | Own group when eligible | `assessment.read`, `approval.read` and `approval.decide` to review. Publication requires `assessment.publish`. |
| Configure and preview academic rollover | — | Own group | `progression.manage` within scope. Exceptions also require `progression.override`. |
| Submit an academic rollover | — | Own group | `progression.manage` and `approval.submit` at institution or group scope |
| Review a rollover or reversal | — | Own group when eligible | `progression.read`, `approval.read` and `approval.decide` at institution or group scope |
| Apply placements and reversals | — | Own group | `progression.execute` within scope. Requesting a reversal also requires `approval.submit` at institution or group scope. |
| View academic standing history | — | Own group | `student.standing.read` at group or institution scope |
| Request or apply an academic standing change | — | Own group | `student.standing.manage` at group or institution scope. Submitting also requires `approval.submit`. |
| Decide a standing change | — | Own group when eligible | `student.standing.read`, `approval.read` and `approval.decide` at group or institution scope |
| Read protected student profiles and contacts | — | Own group | `student.profile.read` at group or institution scope |
| Edit personal details and contacts | — | Own group | `student.profile.manage` at group or institution scope. The screen also requires `student.profile.read`. |
| Read academic history | — | Own group | `student.history.read` at group or institution scope. Opening from the registry also uses `student.read`. |
| Export academic history | — | Own group | `student.history.read` and `student.history.export` at group or institution scope |
| View and configure graduation | — | Own group | `graduation.read` to view. `graduation.configure` to edit the regulation's policy. |
| Request, review and award graduation | — | Own group when eligible | Submit with `graduation.submit` and `approval.submit`. Review needs `graduation.read`, `approval.read` and `approval.decide`. Award with `graduation.award`. |
| View or manage alumni | — | Own group | `alumni.read` for the institution or group directory and detail. `alumni.manage` to convert a graduate, edit details, archive or restore. |
| View or configure section capacity | — | Own hierarchy | `progression.read` for seat availability. `progression.manage` to set the limit. |
| View, issue or revoke student cards | — | Own group | `student.card.read` for history. `student.card.issue` for issuance and revocation at group or institution scope. |
| Verify a student ID number | — | Own group | `student.card.verify` at group or institution scope |
| View and manage individual placement | — | Own group | `student.placement.read` to view. `student.placement.manage` to apply or close. Submission also needs `approval.submit`. |
| Review a section change | — | Own group when eligible | `student.placement.read`, `approval.read` and `approval.decide` at group or institution scope |

A role never combines permissions from another assignment. Effective scope is the assigned node and permitted descendants. The requester cannot decide their own request. Each earlier stage reviewer is ineligible at subsequent stages. A template can require a specific custom approver role. Group administrators are subject to those stage rules.

The demo provisions institution-scoped Admissions Officer and Admissions Reviewer roles with disjoint write and decision rights. The full default office catalog from the product brief is pending.

The course delivery and timetable screens require `academic.read`. Attendance recorders using the workspace also need `attendance.read` to open the sheet. Room maintenance uses `directory.write` at group, institution or campus scope.

Publish a template with key `attendance-correction` from **Approvals → Templates**. A reviewer sees the student and correction details with `attendance.read` and `approval.read`. In the local demo, `aster-attendance-reviewer` can review changes for Aster Institute of Technology under its seeded template.

Publish a template with key `assessment-results` and at least two stages. The first requires marks verification. Subsequent reviewers are distinct from earlier reviewers, marks authors and the submitter. For staff browsing through Course delivery, grant `academic.read` along with the relevant assessment read permission.

Publish a `course-completion` template for an independent course result reviewer. The `assessment.results` permission allows the holder to read published assessment and course reports within their scope.

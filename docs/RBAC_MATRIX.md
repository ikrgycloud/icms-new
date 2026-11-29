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
| Read attendance sheets and course totals | — | Own group | `attendance.read` within assigned scope |
| Save and finalize attendance sheets | — | Own group | `attendance.record` within assigned scope |

A role never combines permissions from another assignment. Effective scope is the assigned node and permitted descendants. The requester cannot decide their own request. Each earlier stage reviewer is ineligible at subsequent stages. A template can require a specific custom approver role. Group administrators are subject to those stage rules.

The demo provisions institution-scoped Admissions Officer and Admissions Reviewer roles with disjoint write and decision rights. The full default office catalog from the product brief is pending.

The course delivery and timetable screens require `academic.read`. Attendance recorders using the workspace also need `attendance.read` to open the sheet. Room maintenance uses `directory.write` at group, institution or campus scope.

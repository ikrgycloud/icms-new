# Workflow guide

Publish a template from **Approvals → Templates**. A template has a stable key and up to eight ordered stages. A stage can require a custom role with permission to decide requests. Publishing a revision affects future submissions and keeps existing requests on the original revision.

An institution request starts at stage one. A qualified reviewer within scope may approve, reject or return a pending request with a reason. Approval advances to the next stage or concludes the request. A requester may cancel their own pending request. Each stage decision records who acted and which role was used.

## Admissions review

Publish a template with key `admissions`. Open an application in **Admissions** to submit its draft. An authorized reviewer opens the request in **Approvals**. A final approval moves the application to Approved. A rejection moves it to Rejected. Return and cancellation put the application back in Draft for correction and resubmission.

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> InReview: Submit
    InReview --> Draft: Return or cancel
    InReview --> Rejected: Reject
    InReview --> Approved: Final approval
    Approved --> Offered: Record offer
    Offered --> Accepted: Record acceptance
    Accepted --> Enrolled: Assign registration number and optional section
    Draft --> Withdrawn: Withdraw
    Approved --> Withdrawn: Withdraw
    Offered --> Withdrawn: Withdraw
    Accepted --> Withdrawn: Withdraw
```

Each decision compares the record version. If it has changed, reload the detail before deciding again. The current engine implements sequential approvals. See the [development status](../DEVELOPMENT_STATUS.md) for later routing and delegation requirements.

## Academic calendar publication

An academic planner prepares and publishes a year calendar with events, holiday ranges, and milestone or window dates. Each publication records the author, version and exact dates. A calendar change creates a new version. A holiday requires a clear teaching timetable for every covered day. The section timetable shows dates intersecting the semester and checks the current calendar before scheduling or rescheduling a class.

## Laboratory scheduling

Register a laboratory under the offering's campus and record how many students it can seat. Select **Laboratory** in the timetable to schedule a practical session. The available space must seat the full offering. The registration limit and room configuration must honor existing future reservations. Move or cancel a future reservation before reducing the seats it depends on or reclassifying its space.

## Attendance corrections

Publish a template with key `attendance-correction`. Each reviewer needs permission to read attendance and decide approvals. An attendance recorder with institutional approval submission permission requests a change from a finalized sheet. The request carries the current mark, the proposed mark and a reason.

While a correction is pending, the sheet and totals use the existing mark. Final approval applies the proposed mark to the sheet and reports. Rejected, returned and cancelled requests remain in the correction history. A new request can be submitted once the previous request reaches a decision.

## Faculty allocation

Add the instructor to the institution's faculty directory under their home department. On a course offering, allocate a lead or co-instructor within the semester dates. Existing and new sessions check for concurrent classes assigned to the same instructor. End the allocation on a selected date or cancel it with a reason. The application preserves the allocation for any recorded past teaching dates.

Publish a faculty planning policy from the directory. Each lesson must fit the effective weekly availability and avoid all-day unavailable dates. A policy can cap the total teaching time for a Monday-through-Sunday week. Future bookings must accommodate a policy change. Instructors with unrestricted hours remain available on dates outside configured unavailable ranges.

## Internal assessment results

Use the `assessment-results` template. Its first stage verifies marks and a later independent reviewer approves results. The application scopes reviewers to the institution and excludes the submitter and everyone who saved marks for that assessment. Each reviewer can decide one stage.

Submitting freezes the marks and assessment settings. Return, rejection or cancellation reopens the draft and retains the decision history. Final approval makes the assessment available for publication. An authorized publisher releases the approved marks register to published-results readers.

## Course results and credits

Use the `course-completion` template to review a weighted batch. The preview captures the completion rule and active course roster. Submitting stores that snapshot under an approval request. A return, rejection or cancellation permits a new preview and submission while retaining the earlier batch. Final approval permits publication of the unchanged results and credits.

## Prerequisite registration

Publish prerequisite rules with the curriculum version. An offering uses the rules on its selected version throughout its lifetime. The registrar can register a student once a passing course result for each prerequisite has been published for that student in the same group and institution. The official result can come from an earlier attempt or from a completed offering in the current term.

For a replacement course, publish a mapping from one prior course in the institution to the new course in the version. The original course can be suspended in the catalog. Its published pass may satisfy the prerequisite and the graduation course, including a basket choice. Graduation counts one result for the replacement, caps accepted equivalent credits at the replacement's value, and retains the source code and batch in the reviewed evidence. Academic history keeps the original attempt and credit award.

## Elective selection

An academic planner publishes named baskets with elective courses, a maximum active choice count per section and a minimum published pass count for graduation. The registrar uses the section offerings under that curriculum version. A withdrawal releases one active choice. At graduation, the policy counts distinct passed courses in each basket using the published results for the placed term and earlier terms.

## Academic rollover and reversal

Use the `academic-rollover` template to review a frozen eligibility snapshot and any exception reasons. The approved snapshot governs the batch. Application compares each selected student's current placement with the approved source, moves the selected students in one transaction, and records the original and destination sections.

Use the `rollover-reversal` template to review a reversal reason. Execution checks that the affected students still hold the placement created by the original rollover and have no registrations in the destination section. The placement history retains both the movement and its reversal.

## Student academic standing

Use the `student-standing` template for detention, suspension, reinstatement, absconded status, discontinuation, expired registration and readmission. An authorized staff member submits the proposed transition and a reason from the student's standing record. An independent reviewer must approve it before the registrar can apply it. Only one request per student can await review or application at a time.

Detained students can register for additional courses and are held during rollover. Suspension, absconded status, discontinuation and expired registration block new registrations and rollover. Reinstatement restores active standing after detention or suspension. An approved readmission restores active standing from absconded, discontinued or expired status under the existing student identity. Placement, fees and any new intake eligibility are separate workflows.

## Graduation

Configure the graduation policy for a regulation with one published curriculum, a qualification and a minimum earned-credit total. The application counts passing published results in the curriculum through the student's placed term and applies the highest earned credit once per course. Every required course must have a passing outcome, every elective basket must meet its pass minimum and the student must be active with their standing reviews settled.

Submit the current criteria and award date under the `graduation` template. The request retains the policy version and the published result references. After an independent reviewer approves it, a registrar awards it if the student's placement and standing still allow it. Graduation preserves academic history and prevents further registrations and placement movements.

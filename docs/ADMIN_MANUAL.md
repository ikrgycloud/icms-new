# Administration manual

1. Apply database migrations and create the platform administrator. Follow the [local or OIDC setup](DEPLOYMENT_GUIDE.md).
2. Sign in as platform administrator, choose **Provision group**, and use **Add administrator** to establish a group administrator.
3. Sign in as the group administrator. Add the institutions and their campuses, optional schools, departments and programs.
4. In **Users & roles**, create a group member, define the role's permissions, and assign it at group, institution, campus or department level. Dates in the assignment form use the operator's local timezone and are stored in UTC.
5. For admissions, assign separate officer and reviewer roles at institution level. Publish the `admissions` template and select a reviewer role for its stage.
6. Open **Academic structure** to add regulations, teaching years, terms, sections and course credits for your programs.
7. Add rooms to the campus directory. Grant course planning, registration, scheduling and attendance permissions to staff who operate those workflows.
8. Publish the `attendance-correction` template and assign eligible approvers independently of the person submitting corrections. Use the relevant offering's **Attendance eligibility** panel to set attendance policy with an authorized role.
9. Publish the `assessment-results` and `course-completion` templates. Assign a marks verifier and an independent result approver. Grant the relevant staff marks entry, configuration and publication permissions.
10. Publish the `academic-rollover` and `rollover-reversal` templates. Assign independent reviewers and grant separate policy, exception and execution permissions where needed.
11. Publish the `student-standing` template. Assign a registrar who can submit and apply standing changes, and a different reviewer with standing read and approval decision permissions.
12. Publish the `graduation` template and assign separate configuration, submission, review and award permissions. Configure the graduation rule against the published curriculum for each participating regulation.
13. Publish the `section-placement` template and grant a different staff member section placement read and approval decision authority.
14. Verify the ledger from **Audit history**. To remove access, revoke an assignment or have a group administrator suspend the member.

Platform group suspension takes effect on the next tenant request. An institution or campus can be suspended without deleting historical rows. Take a database backup before any deployment migration. The [RBAC matrix](RBAC_MATRIX.md) documents management limits.

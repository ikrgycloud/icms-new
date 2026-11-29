# Architecture

ICMS Enterprise uses a FastAPI modular monolith, a same-origin React workspace, and a relational database. PostgreSQL is the primary database. SQLite supports native development and pre-existing installations.

```mermaid
flowchart LR
    Browser[React workspace] -->|same-origin JSON| API[FastAPI /api/v1]
    Browser -. browser OIDC .-> Issuer[External identity provider]
    API -. verifies signed access token .-> Issuer
    API --> Identity[Identity and scope]
    Identity --> Directory[Organization directory]
    Identity --> Governance[Approvals]
    Directory --> Academics[Academic structure and courses]
    Academics --> Teaching[Course delivery]
    Teaching --> Timetable[Timetable and attendance]
    Teaching --> Results[Assessments and course results]
    Identity --> Admissions[Admissions and student records]
    Governance --> Admissions
    Governance --> Timetable
    Governance --> Results
    Directory --> Audit[Tenant audit ledger]
    Governance --> Audit
    Admissions --> Audit
    Teaching --> Audit
    Timetable --> Audit
    Results --> Audit
    Identity --> Audit
    Audit --> DB[(PostgreSQL)]
    Directory --> DB
    Identity --> DB
    Governance --> DB
    Academics --> DB
    Teaching --> DB
    Timetable --> DB
    Results --> DB
    Admissions --> DB
```

| Area | Implementation |
| --- | --- |
| Core | Application composition, database sessions, request correlation, errors and configuration |
| Directory | Group, institution, campus, optional school, department and program relationships |
| Identity | Local sessions, OIDC subject binding, tenant roles and dated role assignments |
| Governance | Immutable template revisions, sequential institution-scoped requests and decision history |
| Academics | Program regulations, calendar bounds, semesters, sections and a credit-bearing course catalog |
| Course delivery | Curriculum snapshots, section offerings and capacity-checked registrations |
| Timetable and attendance | Campus rooms, conflict-checked sessions, roster snapshots, approved corrections and offering eligibility policies |
| Assessment and course results | Draft marks, grade thresholds, independent review, immutable publication and course credit snapshots |
| Admissions | Application state machine, governance link, atomic enrolment and optional initial section |
| Audit | Per-tenant sequence, hash chain, scoped inspection and verification |
| Web workspace | Route-level features, Material UI, TanStack Query, form validation and scoped navigation |

A request authenticates before resolving its active role. Tenant handlers set a PostgreSQL transaction variable and apply organization predicates. A mutation and its business audit entry commit together. An approval decision that changes an admission also writes the application status within that transaction. Final approval of an attendance correction selects that revised mark in reports, preserving the original. ACL checks are made by the API independently of what the browser displays.

Migrate with Alembic before starting the canonical app. The original `app:app` entry point also mounts a local compatibility API. It uses the same registry tables and audit service.

Reference review used `ikrgycloud/ICMS` at `75631fd00b60ab4ff12ecdfaaa43719c521d735f`. Its role switching, independent approvals and application stages informed the workflow. The new repository owns its data model and UI. The decision to store explicit group memberships and scope paths is independent of the reference office catalog.

Upcoming infrastructure is tracked in the [development status](../DEVELOPMENT_STATUS.md).

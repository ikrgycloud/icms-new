# System requirements

| ID | Current contract | Verification |
| --- | --- | --- |
| CORE-01 | Migrations initialize PostgreSQL or SQLite and preserve the original directory schema on upgrade | Migration integration tests |
| TEN-01 | Visible groups and registry records are derived from authenticated scope | Cross-group and cross-institution API checks |
| TEN-02 | Registry updates require the current record version. Suspension blocks writes below that node. | API checks for stale updates and suspended parents |
| IAM-01 | Each request uses one active, valid assignment with access to its own scope and permitted descendants. | Scoped assignment tests |
| IAM-02 | Local sessions are revocable and expire. Cookie mutations require the application origin. | Session and origin tests |
| IAM-03 | OIDC mode validates issuer, audience, signature, lifetime, MFA ACR and the bound local subject | Signed-token integration tests |
| GOV-01 | Requests retain their template revision and progress through ordered stages | Sequential review integration tests |
| GOV-02 | Requesters and earlier reviewers cannot approve a later stage. Concurrent decisions admit one winner. | Independent and concurrent decision tests |
| ACAD-01 | Every semester fits an academic year. Concurrent edits and semester creation preserve date bounds. | Academic API and concurrency tests |
| ACAD-02 | Course codes are unique within the program and credit values preserve two decimal places. | API and browser tests |
| ADM-01 | An applicant can be registered once, only after approval, offer and recorded acceptance, with optional placement in the student's institution | API and Chromium enrolment flows |
| AUD-01 | Business records and audit entries commit atomically. Each group ledger can be verified. | Concurrency, append-only and API verification tests |
| UI-01 | Provisioning, directory, access, approvals, admissions and audit are available through role-aware screens | Chromium E2E and checked API contracts |

Engineering acceptance targets from the brief are 100 institutions per educational group, 50,000 students per large institution, 5,000 concurrent users under an agreed workload, routine API p95 at or below 500 ms, 99.95% availability, one-hour RTO, and five-minute RPO. Load, recovery and operational validation are pending.

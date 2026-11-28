# System requirements

| ID | Current contract | Verification |
| --- | --- | --- |
| CORE-01 | Migrations initialize PostgreSQL or SQLite and preserve the original directory schema on upgrade | Migration integration tests |
| TEN-01 | Visible groups and registry records are derived from authenticated scope | Cross-group and cross-institution API checks |
| TEN-02 | Registry updates require the current record version; suspension blocks writes below that node | API checks for stale updates and suspended parents |
| IAM-01 | Each request uses one active, valid assignment; group access does not flow upward | Scoped assignment tests |
| IAM-02 | Local sessions are revocable and expire. Cookie mutations require the application origin. | Session and origin tests |
| IAM-03 | OIDC mode validates issuer, audience, signature, lifetime, MFA ACR and the bound local subject | Signed-token integration tests |
| GOV-01 | Requests retain their template revision and progress through ordered stages | Sequential review integration tests |
| GOV-02 | Requesters and earlier reviewers cannot approve a later stage. Concurrent decisions admit one winner. | Independent and concurrent decision tests |
| ADM-01 | An applicant can be registered once, only after approval, offer and recorded acceptance | API and Chromium enrolment flows |
| AUD-01 | Business records and audit entries commit atomically. Each group ledger can be verified. | Concurrency, append-only and API verification tests |
| UI-01 | Provisioning, directory, access, approvals, admissions and audit are available through role-aware screens | Chromium E2E and checked API contracts |

Engineering acceptance targets from the brief are 100 institutions per educational group, 50,000 students per large institution, 5,000 concurrent users under an agreed workload, routine API p95 at or below 500 ms, 99.95% availability, one-hour RTO, and five-minute RPO. Load, recovery and operational validation are pending.

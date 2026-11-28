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
| `GET /groups/{id}/audit`, `POST /groups/{id}/audit/verify` | Browse and verify the ledger |

Use `X-ICMS-Grant` with an assignment ID returned by the session endpoint to select a role. Omit it to use the first active assignment. In OIDC mode send `Authorization: Bearer <access-token>`. Local API clients keep the session cookie and set `Origin` to the application origin when mutating. Most paged lists accept `q` and `offset`. The audit ledger pages using the `next_before` cursor.

A v1 error includes `error.message` and `error.request_id`. Validation errors include field paths and error codes. A `409` on a versioned resource means the client must reload or resolve a data conflict before retrying. Missing or out-of-scope objects use `404`. The `X-Request-ID` response header correlates API requests with application and audit records.

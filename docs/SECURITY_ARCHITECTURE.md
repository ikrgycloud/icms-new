# Security architecture

Tenant and organizational scope are resolved from the authenticated account and a single assigned role. Cross-group lookups are filtered by trusted group ID. Institution approval, admission and student records additionally filter by the issuer's active institutional assignment. Custom access managers can grant permissions within their own active role. Platform administrators provision tenants and owners through a separate API and receive platform counts. Tenant operational data requires a tenant account.

PostgreSQL forces row-level policies on the access, audit, governance, admissions, student and academic tables. The application sets the tenant identifier inside its request transaction after checking the user and path. Composite foreign keys keep business associations within a tenant. Directory tables inherited from the foundation use server-side ancestry checks.

Local authentication uses Argon2id and a random, revocable 8-hour session. The API stores a SHA-256 token digest and sends an HTTP-only, SameSite Strict cookie with Secure set on HTTPS. Origin checks protect cookie-authenticated mutations. PostgreSQL and SQLite maintain atomic account and source-IP login budgets. The original HTTP Basic endpoints are available through the local compatibility entry point.

OIDC uses a configured HTTPS issuer and JWKS endpoint with RS256, approved audience, explicit access-token claims, a maximum 15-minute lifetime, and the configured MFA ACR. Each trusted subject must map to an enabled local account. The browser uses authorization code with PKCE and keeps tokens in memory. Staging and production require the configured browser client in the token's authorized party claim. The release fixture exercises real Keycloak OTP. Institution realm acceptance, external token revocation and refresh-token policy remain open.

The ledger records the actor, active role, organization and request identifier. Business services choose fields explicitly. Admissions names, email addresses and passwords are omitted from ledger data. Approval reasons are stored in scoped decision history. The append-only database trigger and chain verification can detect drift. Durable external anchoring and verification against privileged rewrites are pending.

Additional controls for public deployment are tracked in [known issues](KNOWN_ISSUES.md).

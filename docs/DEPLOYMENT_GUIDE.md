# Deployment guide

## Local development

Follow the [README](../README.md) to generate a private local environment file and start Compose. It creates distinct database accounts with randomly generated passwords. Only the web port is published, on loopback. Use `ICMS_WEB_PORT` to choose an alternate port. The API and migration jobs both use the pinned Python requirements. The web image uses the npm lockfile and serves the built SPA through Nginx.

If your environment intercepts HTTPS with a trusted enterprise CA, pass the local CA bundle as a BuildKit secret:

```sh
ICMS_BUILD_CA_FILE=/path/to/approved-ca-bundle.pem \
  docker compose -f docker-compose.yml -f docker-compose.proxy.yml up --build --wait
```

The CA is available only during package installation. TLS and package integrity checks remain enabled.

## OIDC staging setup

Configure an HTTPS Keycloak-compatible issuer with a public browser client using authorization code with PKCE. Register the deployment's exact `/auth/callback` URI, web origin and logout redirect. Configure an audience for the API, a trusted MFA ACR and access-token lifetime of at most 15 minutes.

| Backend setting | Use |
| --- | --- |
| `ICMS_ENVIRONMENT=staging` | Require PostgreSQL, OIDC and an HTTPS public origin |
| `ICMS_AUTH_MODE=oidc` | Select external identity |
| `ICMS_PUBLIC_ORIGIN` | Canonical HTTPS application origin |
| `ICMS_OIDC_ISSUER` | Exact HTTPS issuer |
| `ICMS_OIDC_JWKS_URL` | Trusted HTTPS signing-key endpoint |
| `ICMS_OIDC_CLIENT_ID` | Browser public client ID |
| `ICMS_OIDC_AUDIENCE` | API audience |
| `ICMS_OIDC_REQUIRED_ACR` | Assurance value that represents verified MFA |
| `DATABASE_URL` | Runtime PostgreSQL connection |

After applying migrations with the migration role, provision a platform subject using `python -m backend.app.cli bootstrap --oidc-subject <subject>`. Additional user accounts are bound by subject via the platform and access screens. The external identity provider remains responsible for enrollment, MFA challenges and password operations.

## Release readiness

Test migrations against a restored copy and verify application health and representative authenticated requests before a rollout. Keep a backup and prefer restore or a tested forward fix if an upgrade fails. Docker Compose is verified as a local development installation. Managed AWS, Terraform, broker infrastructure, production TLS termination and monitoring are future deployment work.

# Deployment guide

The release image runs the web workspace and API on port 8010. It runs as UID 10001, works with a read-only root filesystem, and publishes liveness at `/livez` and readiness at `/readyz`. Readiness checks the Alembic revision and the restricted application database role. The application uses the configured HTTPS origin and a Keycloak-compatible OIDC provider in staging and production.

[Development status](../DEVELOPMENT_STATUS.md) lists the ERP workflows in this release and the product requirements still pending.

## Build and verify the release image

Build on a Docker host with Compose v2. For the browser test, run `npm ci` in `frontend` and install Chromium with `npx playwright install --with-deps chromium` or set `ICMS_CHROMIUM_PATH` to a compatible installed Chromium.

```sh
./scripts/build-release.sh icms-release:verify
./scripts/test-release.sh icms-release:verify
```

The test creates disposable TLS certificates, a PostgreSQL database with separate migration and runtime roles, and a Keycloak realm. It exercises the release image through the TLS edge, signs in through Keycloak with S256 PKCE and OTP, and checks the application subject binding. The fixture publishes loopback ports 3453, 3553 and 8012 for the duration of the test.

When using an enterprise build proxy, set `ICMS_BUILD_CA_FILE` to the approved CA bundle for the build command. The bundle is mounted during dependency installation. For development Compose use the procedure in the [README](../README.md).

The manual GitHub Actions release workflow runs the source checks and the image smoke test before publishing a commit-tagged image to an immutable ECR repository. Configure the GitHub `release` environment with `ICMS_RELEASE_ROLE_ARN`, `ICMS_AWS_REGION` and `ICMS_ECR_REPOSITORY`. The release role uses GitHub OIDC and needs permission to push and describe images in that repository. The workflow records the digest to use for deployment. The build script can also run in an existing Jenkins job.

## PostgreSQL and identity inputs

Use a private PostgreSQL database with SSL enabled. A migration role owns the ICMS schema. A separate application role has data access and is subject to row-level security. On a newly created empty database, connect as its administrator and run [init.sql](../infrastructure/postgres/init.sql) with `psql -f`. Supply freshly generated independent values in the secure process environment as `ICMS_DB_APP_PASSWORD` and `ICMS_DB_MIGRATOR_PASSWORD`. The script creates roles and sets ownership in one transaction. Keep both URLs and credentials in a secret store.

In Keycloak, configure a public browser client using authorization code with S256 PKCE, the exact `/auth/callback` redirect, the canonical web origin, and a post-logout redirect for that origin with its trailing slash. Add the API audience to the access token and configure an MFA authentication level and matching ACR. Access tokens have a maximum supported lifetime of 15 minutes. The application accepts signed RS256 Keycloak bearer tokens from the configured issuer and authorized browser client. Users must be provisioned and bound to their exact provider subjects.

| Runtime setting | Purpose |
| --- | --- |
| `ICMS_ENVIRONMENT` | `staging` or `production` |
| `ICMS_AUTH_MODE` | `oidc` |
| `ICMS_PUBLIC_ORIGIN` | Canonical HTTPS origin without a trailing slash |
| `ICMS_OIDC_ISSUER` | Exact HTTPS realm issuer |
| `ICMS_OIDC_JWKS_URL` | HTTPS signing-key URI from that realm |
| `ICMS_OIDC_CLIENT_ID` | Public browser client ID |
| `ICMS_OIDC_AUDIENCE` | API audience added to access tokens |
| `ICMS_OIDC_REQUIRED_ACR` | Provider assurance value for verified MFA |
| `DATABASE_URL` or `DATABASE_URL_FILE` | Restricted application-role PostgreSQL URL including `?sslmode=verify-full` |
| `ICMS_DB_CA_PEM` | Public trusted PostgreSQL CA bundle. Alternatively supply the trusted CA with `sslrootcert` in the URL. |

Use the database hostname covered by its TLS certificate. For Amazon RDS, use the regional CA bundle applicable to the instance. [RDS certificate bundles](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.SSL.html) Put the migration-role URL in the migration task's settings and the application-role URL in the app task's settings.

## Single-host deployment behind an HTTPS edge

Use [compose.release.yml](../compose.release.yml) with an HTTPS reverse proxy forwarding the canonical domain to the local release port. Set `ICMS_RELEASE_IMAGE` to the published image digest and point `ICMS_RUNTIME_ENV_FILE` and `ICMS_MIGRATION_ENV_FILE` at separate private files containing the runtime and migration settings. Use a protected environment file or a mounted secret file for the URL. Set `ICMS_DEPLOYMENT_TIER=staging` for staging.

```sh
docker compose -f compose.release.yml run --rm migrate
docker compose -f compose.release.yml run --rm --no-deps app python -m backend.app.cli preflight
docker compose -f compose.release.yml run --rm --no-deps app \
  python -m backend.app.cli bootstrap --oidc-subject '<verified-provider-subject>'
docker compose -f compose.release.yml up -d --wait app
```

Bootstrap creates the first platform administrator. Existing deployments can skip that command. Confirm that the public HTTPS endpoint returns ready, complete MFA sign-in as the bound administrator, and verify a representative tenant operation before reopening traffic.

## AWS deployment

The [data stack](../infrastructure/terraform/data) creates a private encrypted RDS PostgreSQL database, an immutable ECR repository, and the database security group in an existing VPC. Use a separate Terraform state for each environment. Set up the encrypted backend and state locking used by your organization before applying. The production database enables Multi-AZ, deletion protection, and 14 days of backup retention.

The [service stack](../infrastructure/terraform/aws) uses private Fargate subnets, an HTTPS ALB with an issued ACM certificate, a WAF association, and CloudWatch logging. The VPC needs private task subnets in two availability zones with egress to ECR, Secrets Manager, logs, and the identity provider. Provide public load balancer subnets and the allowed client CIDRs. The optional Route 53 record points the canonical domain at the load balancer. Create equivalent DNS separately if your zone uses another provider.

1. Provision or identify the database and ECR repository. Prepare the ICMS roles and store the application and migration connection URLs as separate Secrets Manager values. Terraform receives the ARNs and public CA only.
2. Build and publish the release image. Plan the service stack with its immutable ECR digest and `desired_count=0` for the initial deployment. After reviewing and applying the plan, export the task network configuration.
3. Run the migration and wait for a successful exit before scaling the service.

   ```sh
   terraform -chdir=infrastructure/terraform/aws output -json task_network_configuration > task-network.json
   ./scripts/ecs-migrate.sh \
     "$(terraform -chdir=infrastructure/terraform/aws output -raw cluster)" \
     "$(terraform -chdir=infrastructure/terraform/aws output -raw migration_task_definition)" \
     task-network.json
   ```

4. Run the application task definition as a one-off ECS task with the same network configuration and the command override `["python","-m","backend.app.cli","bootstrap","--oidc-subject","<verified-provider-subject>"]`. Check that the task exits successfully. Set the desired app task count, deploy, and verify the authenticated staging workflow at the canonical origin.

Terraform checks use a mocked AWS provider. Confirm the real account plan, service health, certificate, DNS, identity provider and database restore procedure in staging before a production rollout.

## Upgrades and rollback

Take a recovery snapshot and rehearse a restore before any schema revision change. For a migration-changing release, drain application traffic and stop the previous task revision before running Alembic. The application intentionally gates startup and readiness on its exact schema revision. PostgreSQL migrations hold a transaction-scoped advisory lock to prevent overlapping runs.

For a release sharing the same schema revision, redeploy the previous immutable image if rollback is needed. After a schema change, use a tested forward fix or an approved restore procedure with an explicit data-recovery decision. Do not point an older image at a newer schema. Check readiness, MFA sign-in and a tenant-scoped action after each rollout or rollback.

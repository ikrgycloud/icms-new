# ICMS Enterprise

ICMS Enterprise is an education ERP in development by IKRGY Infotech Pvt Ltd. This milestone connects tenant administration, a scoped organization and academic catalog, approval decisions, and a staff-operated admissions workflow through enrolment and initial section placement. See [development status](DEVELOPMENT_STATUS.md) for the implementation boundary.

## Local PostgreSQL and web workspace

Prerequisites are Docker with Compose v2 and Python 3 for generating local database passwords. From the repository root:

```sh
./scripts/local-db-env.sh
docker compose up --build --wait
```

The first command creates a private, Git-ignored `.env`. It will refuse to overwrite an existing file. The web workspace is on `http://127.0.0.1:3000`. Compose applies Alembic migrations before starting the API. PostgreSQL runs on an internal network and has separate migration and application roles.

Choose one initial account setup:

- Empty workspace. Run `docker compose exec api python bootstrap.py`, choose a password, and sign in as `platform-admin`. Provision a group and its first administrator.
- Synthetic workspace. Run `docker compose exec -T api python -m backend.app.demo > .icms-demo-credentials.json` after setting `umask 077`. Use `aster-admin` for the group workspace, `aster-admissions` to submit an application, and `aster-reviewer` to decide its approval. The command generates fresh passwords and requires an empty database.

See the [deployment guide](docs/DEPLOYMENT_GUIDE.md) for local TLS proxy builds and external OIDC configuration.

## Release deployment

The production image packages the workspace and API together. It requires verified PostgreSQL TLS, a restricted database role and an HTTPS OIDC deployment. See the [deployment guide](docs/DEPLOYMENT_GUIDE.md) for release builds, the Keycloak smoke test, single-host Compose and AWS Terraform.

## Native development

Use Python 3.12 and Node 22.13 or newer. The native default is SQLite.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/python -m alembic upgrade head
.venv/bin/python bootstrap.py
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8010
```

In a second terminal, run `cd frontend && npm ci && npm run dev`. Vite serves the workspace on port 3000 and proxies the API on port 8010. The API schema is available at `http://127.0.0.1:8010/docs`. To use synthetic data, run the demo generator in place of `bootstrap.py` with `--credentials-file .icms-demo-credentials.json`.

An existing database created by the original, unversioned foundation needs one-time adoption. Follow the [data migration guide](docs/DATA_MIGRATION_GUIDE.md) before upgrading it.

## Verification

```sh
.venv/bin/python -m pytest -q
.venv/bin/ruff check
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
npx playwright install chromium
cd ..
./scripts/test-browser.sh
```

The [test strategy](docs/TEST_STRATEGY.md) describes PostgreSQL and browser coverage. The [user manual](docs/USER_MANUAL.md) walks through provisioning, approval review, and enrolment.

## Engineering references

- [Architecture](docs/ARCHITECTURE.md), [database](docs/DATABASE_DESIGN.md), and [API guide](docs/API_GUIDE.md)
- [Business requirements](docs/BRD.md), [system requirements](docs/SRS.md), and [requirements traceability](docs/REQUIREMENTS_TRACEABILITY_MATRIX.md)
- [Security](docs/SECURITY_ARCHITECTURE.md), [RBAC matrix](docs/RBAC_MATRIX.md), and [workflow guide](docs/WORKFLOW_GUIDE.md)
- [Administration](docs/ADMIN_MANUAL.md), [known issues](docs/KNOWN_ISSUES.md), and [release notes](docs/RELEASE_NOTES.md)

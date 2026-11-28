# Data migration guide

## Original unversioned ICMS database

1. Back up the original registry. Confirm you are connected to the intended development or migration database.
2. Run `.venv/bin/python -m backend.app.cli adopt-legacy` at the repository root. The command checks that the tables, columns and primary keys match the original unversioned foundation before recording revision `0001`.
3. Run `.venv/bin/python -m alembic upgrade head`. Use `DATABASE_URL` for PostgreSQL.
4. Check `.venv/bin/python -m alembic current`, your original group and program counts, and a scoped sign-in. Preserve the backup for recovery.

The upgrade keeps original IDs, account hashes and registry rows. Existing group administrators retain owner access. Legacy audit events remain in their original table. New operations populate the verifiable ledger, which begins at its own first event. Fresh databases can run `alembic upgrade head` directly.

Customer imports, mapping, preview, reconciliation and controlled rollback are pending. No conversion from the reference repository has been implemented.

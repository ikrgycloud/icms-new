"""Scoped student ID card issuance and revocation.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

TABLE = "student_id_cards"
GUARDS = (
    (
        "INSERT",
        "student_card_issue_guard",
        """
        NEW.revoked_at IS NOT NULL OR NEW.revocation_reason IS NOT NULL OR NOT EXISTS (
            SELECT 1 FROM student_records s
            JOIN admission_applications a ON a.id = s.application_id
            JOIN institutions i ON i.id = s.institution_id
            WHERE s.id = NEW.student_id AND s.group_id = NEW.group_id AND s.institution_id = NEW.institution_id
              AND s.registration_number = NEW.registration_number AND a.applicant_name = NEW.student_name
              AND i.name = NEW.institution_name
        ) OR COALESCE((
            SELECT target_status FROM student_standing_changes c
            WHERE c.student_id = NEW.student_id AND c.applied_version IS NOT NULL
            ORDER BY c.applied_version DESC LIMIT 1
        ), 'active') NOT IN ('active', 'detained') OR EXISTS (
            SELECT 1 FROM student_graduations g WHERE g.student_id = NEW.student_id AND g.awarded_at IS NOT NULL
        )
    """,
        "Student ID cards require the official identity and eligible standing",
    ),
    (
        "UPDATE",
        "student_card_revocation_guard",
        """
        OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NULL OR NEW.revocation_reason IS NULL
        OR NEW.number <> OLD.number OR NEW.student_id <> OLD.student_id OR NEW.group_id <> OLD.group_id
        OR NEW.institution_id <> OLD.institution_id OR NEW.student_name <> OLD.student_name
        OR NEW.registration_number <> OLD.registration_number OR NEW.institution_name <> OLD.institution_name
        OR NEW.issued_on <> OLD.issued_on OR NEW.valid_until <> OLD.valid_until OR NEW.created_at <> OLD.created_at
    """,
        "Issued identity cards can only be revoked",
    ),
    ("DELETE", "student_card_history_guard", "TRUE", "Issued identity card history is retained"),
)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("number", sa.String(16), primary_key=True),
        sa.Column("student_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("student_name", sa.String(160), nullable=False),
        sa.Column("registration_number", sa.String(40), nullable=False),
        sa.Column("institution_name", sa.String(160), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("revocation_reason", sa.String(300)),
        sa.ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        sa.CheckConstraint("issued_on <= valid_until"),
        sa.CheckConstraint("(revoked_at IS NULL) = (revocation_reason IS NULL)"),
        sa.CheckConstraint("revoked_at IS NULL OR revoked_at >= created_at"),
    )
    op.create_index("ix_student_card_history", TABLE, ["student_id", "created_at", "number"])
    op.create_index(
        "uq_open_student_card",
        TABLE,
        ["student_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        sqlite_where=sa.text("revoked_at IS NULL"),
    )
    if postgres():
        scope = "group_id = current_setting('icms.group_id', true)"
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON {TABLE} USING ({scope}) WITH CHECK ({scope})")
    for event, name, invalid, message in GUARDS:
        if postgres():
            row = "OLD" if event == "DELETE" else "NEW"
            op.execute(f"""
                CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF {invalid} THEN
                        RAISE EXCEPTION '{message}' USING ERRCODE = '23514';
                    END IF;
                    RETURN {row};
                END;
                $$
            """)
            op.execute(
                f"CREATE TRIGGER {name} BEFORE {event} ON {TABLE} FOR EACH ROW EXECUTE FUNCTION {name}()"
            )
        else:
            op.execute(f"""
                CREATE TRIGGER {name} BEFORE {event} ON {TABLE} WHEN {invalid}
                BEGIN SELECT RAISE(ABORT, '{message}'); END
            """)


def downgrade() -> None:
    for _, name, _, _ in GUARDS:
        op.execute(f"DROP TRIGGER {name} ON {TABLE}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(TABLE)

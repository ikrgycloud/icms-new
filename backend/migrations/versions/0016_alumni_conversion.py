"""One scoped alumni record for each reviewed graduation.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

GUARDS = (
    (
        "insert",
        "alumni_conversion_guard",
        """
        NEW.version <> 1 OR NEW.archived OR NOT EXISTS (
            SELECT 1 FROM student_graduations g
            WHERE g.id = NEW.graduation_id AND g.student_id = NEW.student_id
              AND g.group_id = NEW.group_id AND g.institution_id = NEW.institution_id AND g.awarded_at IS NOT NULL
        )
    """,
        "An awarded graduation is required for alumni conversion",
    ),
    (
        "update",
        "alumni_identity_guard",
        """
        NEW.graduation_id <> OLD.graduation_id OR NEW.student_id <> OLD.student_id
        OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
        OR NEW.converted_at <> OLD.converted_at OR NEW.version <> OLD.version + 1
    """,
        "Alumni identity and conversion time are retained",
    ),
    ("delete", "alumni_delete_guard", "TRUE", "Use archive to retain the alumni history"),
)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_index(
        "uq_graduation_scope",
        "student_graduations",
        ["id", "student_id", "group_id", "institution_id"],
        unique=True,
    )
    op.create_table(
        "alumni_records",
        sa.Column("student_id", sa.String(36), primary_key=True),
        sa.Column("graduation_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("contact_email", sa.String(200)),
        sa.Column("employer", sa.String(160)),
        sa.Column("position", sa.String(120)),
        sa.Column("employment_city", sa.String(120)),
        sa.Column("archived", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("converted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1"),
        sa.ForeignKeyConstraint(
            ["graduation_id", "student_id", "group_id", "institution_id"],
            [
                "student_graduations.id",
                "student_graduations.student_id",
                "student_graduations.group_id",
                "student_graduations.institution_id",
            ],
        ),
    )
    op.create_index(
        "ix_alumni_scope", "alumni_records", ["group_id", "institution_id", "archived", "student_id"]
    )
    if postgres():
        scope = "group_id = current_setting('icms.group_id', true)"
        op.execute("ALTER TABLE alumni_records ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE alumni_records FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON alumni_records USING ({scope}) WITH CHECK ({scope})")
    for event, name, invalid, message in GUARDS:
        if postgres():
            row = "OLD" if event == "delete" else "NEW"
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
            op.execute(f"""CREATE TRIGGER {name} BEFORE {event.upper()} ON alumni_records
                        FOR EACH ROW EXECUTE FUNCTION {name}()""")
        else:
            op.execute(f"""CREATE TRIGGER {name} BEFORE {event.upper()} ON alumni_records
                        WHEN {invalid} BEGIN SELECT RAISE(ABORT, '{message}'); END""")


def downgrade() -> None:
    for _, name, _, _ in GUARDS:
        op.execute(f"DROP TRIGGER {name} ON alumni_records" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table("alumni_records")
    op.drop_index("uq_graduation_scope", table_name="student_graduations")

"""Reviewed academic standing.

Revision ID: 0012
Revises: 0011
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "student_standing_changes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.String(length=600), nullable=False),
        sa.Column("previous_status", sa.String(length=16), nullable=False),
        sa.Column("target_status", sa.String(length=16), nullable=False),
        sa.Column("previous_version", sa.Integer(), nullable=False),
        sa.Column("applied_version", sa.Integer(), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "action IN ('detain', 'suspend', 'reinstate', 'record_absconded', 'discontinue', 'expire', 'readmit')"
        ),
        sa.CheckConstraint(
            "previous_status IN ('active', 'detained', 'suspended', 'absconded', 'discontinued', 'expired')"
        ),
        sa.CheckConstraint(
            "target_status IN ('active', 'detained', 'suspended', 'absconded', 'discontinued', 'expired')"
        ),
        sa.CheckConstraint("(applied_at IS NULL) = (applied_version IS NULL)"),
        sa.CheckConstraint("applied_version IS NULL OR applied_version = previous_version + 1"),
        sa.CheckConstraint("previous_status <> target_status"),
        sa.CheckConstraint("previous_version >= 0"),
        sa.ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_records.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("student_id", "applied_version"),
    )
    with op.batch_alter_table("student_standing_changes", schema=None) as batch_op:
        batch_op.create_index("ix_standing_history", ["student_id", "group_id"], unique=False)

    install_guards()


def downgrade() -> None:
    for table, event, name in GUARDS:
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    with op.batch_alter_table("student_standing_changes", schema=None) as batch_op:
        batch_op.drop_index("ix_standing_history")

    op.drop_table("student_standing_changes")


GUARDS = (
    ("student_standing_changes", "insert", "standing_request_guard"),
    ("student_standing_changes", "update", "standing_application_guard"),
    ("student_standing_changes", "delete", "standing_history_guard"),
    ("course_registrations", "insert", "registration_standing_insert_guard"),
    ("course_registrations", "update", "registration_standing_update_guard"),
)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def guard(table, event, name, invalid, message):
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
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {table}
            FOR EACH ROW EXECUTE FUNCTION {name}()
        """)
    else:
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {table}
            WHEN {invalid}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)


def install_guards():
    if postgres():
        scope = "group_id = current_setting('icms.group_id', true)"
        op.execute("ALTER TABLE student_standing_changes ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE student_standing_changes FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_scope ON student_standing_changes USING ({scope}) WITH CHECK ({scope})"
        )

    def latest(field, default):
        return f"""COALESCE((
            SELECT {field} FROM student_standing_changes c
            WHERE c.student_id = NEW.student_id AND c.applied_version IS NOT NULL
            ORDER BY c.applied_version DESC LIMIT 1
        ), {default})"""

    status = latest("target_status", "'active'")
    matches_current = (
        f"NEW.previous_version = {latest('applied_version', '0')} AND NEW.previous_status = {status}"
    )
    guard(
        *GUARDS[0],
        f"""
        NEW.applied_at IS NOT NULL OR NEW.applied_version IS NOT NULL OR NOT ({matches_current})
        OR NOT EXISTS (
            SELECT 1 FROM student_records s
            JOIN approval_requests a ON a.id = NEW.id AND a.group_id = s.group_id AND a.institution_id = s.institution_id
            JOIN approval_templates t ON t.id = a.template_id AND t.group_id = a.group_id
            WHERE s.id = NEW.student_id AND s.group_id = NEW.group_id AND s.institution_id = NEW.institution_id
              AND a.status = 'pending' AND t.key = 'student-standing'
        )
        OR NOT (
            (NEW.action = 'detain' AND NEW.previous_status = 'active' AND NEW.target_status = 'detained')
            OR (NEW.action = 'suspend' AND NEW.previous_status IN ('active', 'detained') AND NEW.target_status = 'suspended')
            OR (NEW.action = 'reinstate' AND NEW.previous_status IN ('detained', 'suspended') AND NEW.target_status = 'active')
            OR (NEW.action = 'record_absconded' AND NEW.previous_status IN ('active', 'detained') AND NEW.target_status = 'absconded')
            OR (NEW.action = 'discontinue' AND NEW.target_status = 'discontinued')
            OR (NEW.action = 'expire' AND NEW.previous_status IN ('active', 'detained', 'suspended') AND NEW.target_status = 'expired')
            OR (NEW.action = 'readmit' AND NEW.previous_status IN ('absconded', 'discontinued', 'expired') AND NEW.target_status = 'active')
        )
    """,
        "Invalid student standing request",
    )
    guard(
        *GUARDS[1],
        f"""
        OLD.applied_at IS NOT NULL OR NEW.applied_at IS NULL OR NEW.applied_version IS NULL
        OR NEW.id <> OLD.id OR NEW.student_id <> OLD.student_id OR NEW.group_id <> OLD.group_id
        OR NEW.institution_id <> OLD.institution_id OR NEW.action <> OLD.action OR NEW.reason <> OLD.reason
        OR NEW.previous_status <> OLD.previous_status OR NEW.target_status <> OLD.target_status
        OR NEW.previous_version <> OLD.previous_version OR NOT ({matches_current})
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
    """,
        "Only the current approved standing change can be applied",
    )
    guard(*GUARDS[2], "TRUE", "Student standing history is retained")
    for table, event, name in GUARDS[3:]:
        guard(
            table,
            event,
            name,
            f"NEW.withdrawn_at IS NULL AND {status} NOT IN ('active', 'detained')",
            "Student standing blocks course registration",
        )

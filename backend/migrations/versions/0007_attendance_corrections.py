"""Approval-backed attendance corrections.

Revision ID: 0007
Revises: 0006
"""

from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attendance_corrections",
        sa.Column("approval_id", sa.String(36), primary_key=True),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("session_id", sa.String(36), nullable=False),
        sa.Column("student_id", sa.String(36), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("previous_mark", sa.String(12), nullable=False),
        sa.Column("requested_mark", sa.String(12), nullable=False),
        sa.Column("reason", sa.String(600), nullable=False),
        sa.ForeignKeyConstraint(
            ["approval_id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["session_id", "student_id"],
            ["attendance_marks.session_id", "attendance_marks.student_id"],
        ),
        sa.UniqueConstraint("session_id", "ordinal"),
        sa.CheckConstraint("ordinal > 0"),
        sa.CheckConstraint("previous_mark IN ('present', 'late', 'absent', 'excused')"),
        sa.CheckConstraint("requested_mark IN ('present', 'late', 'absent', 'excused')"),
        sa.CheckConstraint("previous_mark <> requested_mark"),
    )
    op.create_index(
        "ix_attendance_correction_student", "attendance_corrections", ["session_id", "student_id", "ordinal"]
    )
    association = """
        SELECT 1 FROM teaching_sessions t
        JOIN attendance_marks m ON m.session_id = t.id
        JOIN student_records s ON s.id = m.student_id
        JOIN approval_requests a ON a.group_id = s.group_id AND a.institution_id = s.institution_id
        JOIN approval_templates p ON p.id = a.template_id AND p.group_id = a.group_id
        WHERE t.id = NEW.session_id AND s.id = NEW.student_id AND t.finalized_at IS NOT NULL
          AND a.id = NEW.approval_id AND a.group_id = NEW.group_id AND a.institution_id = NEW.institution_id
          AND a.status = 'pending' AND p.key = 'attendance-correction'
    """
    if op.get_context().dialect.name == "postgresql":
        policy = "group_id = current_setting('icms.group_id', true)"
        op.execute("ALTER TABLE attendance_corrections ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE attendance_corrections FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_scope ON attendance_corrections USING ({policy}) WITH CHECK ({policy})"
        )
        op.execute(f"""
            CREATE FUNCTION attendance_correction_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP <> 'INSERT' THEN
                    RAISE EXCEPTION 'Attendance correction submissions are immutable' USING ERRCODE = '23514';
                END IF;
                IF NOT EXISTS ({association}) THEN
                    RAISE EXCEPTION 'Invalid attendance correction association' USING ERRCODE = '23503';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER attendance_correction_guard BEFORE INSERT OR UPDATE OR DELETE ON attendance_corrections
            FOR EACH ROW EXECUTE FUNCTION attendance_correction_guard()
        """)
    else:
        op.execute(f"""
            CREATE TRIGGER attendance_correction_guard_insert BEFORE INSERT ON attendance_corrections
            WHEN NOT EXISTS ({association})
            BEGIN SELECT RAISE(ABORT, 'Invalid attendance correction association'); END
        """)
        for event in ("UPDATE", "DELETE"):
            op.execute(f"""
                CREATE TRIGGER attendance_correction_guard_{event.lower()} BEFORE {event} ON attendance_corrections
                BEGIN SELECT RAISE(ABORT, 'Attendance correction submissions are immutable'); END
            """)


def downgrade() -> None:
    op.drop_table("attendance_corrections")
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP FUNCTION attendance_correction_guard()")

"""Teaching timetable and student attendance.

Revision ID: 0006
Revises: 0005
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "campus_rooms",
        sa.Column("campus_id", sa.String(length=36), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.ForeignKeyConstraint(
            ["campus_id"],
            ["campuses.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("campus_id", "name"),
    )
    with op.batch_alter_table("campus_rooms", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_campus_rooms_campus_id"), ["campus_id"], unique=False)

    op.create_table(
        "teaching_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("offering_id", sa.String(length=36), nullable=False),
        sa.Column("room_id", sa.String(length=36), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("starts_at < ends_at"),
        sa.CheckConstraint("version > 0"),
        sa.ForeignKeyConstraint(
            ["offering_id"],
            ["course_offerings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["room_id"],
            ["campus_rooms.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("teaching_sessions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_teaching_sessions_offering_day", ["offering_id", "session_date"], unique=False
        )
        batch_op.create_index("ix_teaching_sessions_room_day", ["room_id", "session_date"], unique=False)

    op.create_table(
        "attendance_marks",
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("mark", sa.String(length=12), nullable=False),
        sa.CheckConstraint("mark IN ('present', 'late', 'absent', 'excused')"),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["teaching_sessions.id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_records.id"],
        ),
        sa.PrimaryKeyConstraint("session_id", "student_id"),
    )
    policies = {
        "campus_rooms": """
            EXISTS(SELECT 1 FROM campuses c JOIN institutions i ON c.institution_id = i.id
                WHERE c.id = campus_rooms.campus_id AND i.group_id = current_setting('icms.group_id', true))
        """,
        "teaching_sessions": "EXISTS(SELECT 1 FROM course_offerings o WHERE o.id = teaching_sessions.offering_id)",
        "attendance_marks": "EXISTS(SELECT 1 FROM teaching_sessions t WHERE t.id = attendance_marks.session_id)",
    }
    if postgres():
        for table, policy in policies.items():
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")

    match(
        "teaching_sessions",
        "teaching_room_scope",
        """
        SELECT 1 FROM course_offerings o
        JOIN academic_sections s ON s.id = o.section_id
        JOIN academic_semesters t ON t.id = s.semester_id
        JOIN academic_years y ON y.id = t.academic_year_id
        JOIN academic_regulations r ON r.id = y.regulation_id
        JOIN programs p ON p.id = r.program_id
        JOIN departments d ON d.id = p.department_id
        JOIN campus_rooms room ON room.campus_id = d.campus_id
        WHERE o.id = NEW.offering_id AND room.id = NEW.room_id
    """,
    )
    match(
        "attendance_marks",
        "attendance_offering_roster",
        """
        SELECT 1 FROM teaching_sessions t
        JOIN course_registrations r ON r.offering_id = t.offering_id
        WHERE t.id = NEW.session_id AND r.student_id = NEW.student_id AND t.finalized_at IS NULL
    """,
    )
    freeze_attendance()
    freeze_finalized_session()


def postgres():
    return op.get_context().dialect.name == "postgresql"


def match(table, name, matching_rows):
    if postgres():
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS ({matching_rows}) THEN
                    RAISE EXCEPTION 'Invalid timetable or attendance association' USING ERRCODE = '23503';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE INSERT OR UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION {name}()
        """)
    else:
        for event in ("INSERT", "UPDATE"):
            op.execute(f"""
                CREATE TRIGGER {name}_{event.lower()} BEFORE {event} ON {table}
                WHEN NOT EXISTS ({matching_rows})
                BEGIN SELECT RAISE(ABORT, 'Invalid timetable or attendance association'); END
            """)


def freeze_attendance():
    condition = """
        EXISTS (SELECT 1 FROM teaching_sessions t WHERE t.id = OLD.session_id AND t.finalized_at IS NOT NULL)
    """
    if postgres():
        op.execute(f"""
            CREATE FUNCTION attendance_preserve_finalized() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF {condition} THEN
                    RAISE EXCEPTION 'Finalized attendance is immutable' USING ERRCODE = '23514';
                END IF;
                IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER attendance_preserve_finalized BEFORE UPDATE OR DELETE ON attendance_marks
            FOR EACH ROW EXECUTE FUNCTION attendance_preserve_finalized()
        """)
    else:
        for event in ("DELETE", "UPDATE"):
            op.execute(f"""
                CREATE TRIGGER attendance_preserve_finalized_{event.lower()} BEFORE {event} ON attendance_marks
                WHEN {condition}
                BEGIN SELECT RAISE(ABORT, 'Finalized attendance is immutable'); END
            """)


def freeze_finalized_session():
    fields = (
        "offering_id",
        "room_id",
        "session_date",
        "starts_at",
        "ends_at",
        "cancelled_at",
        "finalized_at",
    )
    comparison = "IS DISTINCT FROM" if postgres() else "IS NOT"
    fields_changed = " OR ".join(f"NEW.{field} {comparison} OLD.{field}" for field in fields)
    immutable = f"OLD.finalized_at IS NOT NULL AND ({fields_changed})"
    if postgres():
        op.execute(f"""
            CREATE FUNCTION teaching_preserve_finalized() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF {immutable} THEN
                    RAISE EXCEPTION 'Finalized sessions are immutable' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER teaching_preserve_finalized BEFORE UPDATE ON teaching_sessions
            FOR EACH ROW EXECUTE FUNCTION teaching_preserve_finalized()
        """)
    else:
        op.execute(f"""
            CREATE TRIGGER teaching_preserve_finalized BEFORE UPDATE ON teaching_sessions
            WHEN {immutable}
            BEGIN SELECT RAISE(ABORT, 'Finalized sessions are immutable'); END
        """)


def downgrade() -> None:
    op.drop_table("attendance_marks")
    with op.batch_alter_table("teaching_sessions", schema=None) as batch_op:
        batch_op.drop_index("ix_teaching_sessions_room_day")
        batch_op.drop_index("ix_teaching_sessions_offering_day")

    op.drop_table("teaching_sessions")
    with op.batch_alter_table("campus_rooms", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_campus_rooms_campus_id"))

    op.drop_table("campus_rooms")

    if postgres():
        for name in (
            "teaching_preserve_finalized",
            "attendance_preserve_finalized",
            "attendance_offering_roster",
            "teaching_room_scope",
        ):
            op.execute(f"DROP FUNCTION {name}()")

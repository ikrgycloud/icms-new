"""Record scoped faculty allocations and enforce instructor timetable constraints.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

FACULTY = "teaching_faculty"
ALLOCATIONS = "faculty_allocations"
SESSIONS = "teaching_sessions"
TRIGGERS = (
    *((FACULTY, event, f"teaching_faculty_{event}") for event in ("insert", "update", "delete")),
    *((ALLOCATIONS, event, f"faculty_allocation_{event}") for event in ("insert", "update", "delete")),
    *((SESSIONS, event, f"teaching_session_faculty_{event}") for event in ("insert", "update")),
)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        FACULTY,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("department_id", sa.String(36), sa.ForeignKey("departments.id"), nullable=False),
        sa.Column("staff_number", sa.String(32), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        sa.UniqueConstraint("institution_id", "staff_number"),
        sa.CheckConstraint("version > 0"),
    )
    op.create_index("ix_teaching_faculty_department", FACULTY, ["department_id", "name", "id"])
    op.create_table(
        ALLOCATIONS,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("offering_id", sa.String(36), sa.ForeignKey("course_offerings.id"), nullable=False),
        sa.Column("faculty_id", sa.String(36), sa.ForeignKey(f"{FACULTY}.id"), nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("role IN ('lead', 'assistant')"),
        sa.CheckConstraint("starts_on <= ends_on"),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("cancelled_at IS NULL OR cancelled_at >= created_at"),
    )
    op.create_index(
        "ix_faculty_allocations_offering_dates", ALLOCATIONS, ["offering_id", "starts_on", "ends_on"]
    )
    op.create_index(
        "ix_faculty_allocations_instructor_dates", ALLOCATIONS, ["faculty_id", "starts_on", "ends_on"]
    )
    if postgres():
        policies = {
            FACULTY: "group_id = current_setting('icms.group_id', true)",
            ALLOCATIONS: f"EXISTS (SELECT 1 FROM {FACULTY} f WHERE f.id = {ALLOCATIONS}.faculty_id)",
        }
        for table, policy in policies.items():
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")
    add_guards()


def add_guards():
    offering_path = """course_offerings offering
        JOIN academic_sections section ON section.id = offering.section_id
        JOIN academic_semesters semester ON semester.id = section.semester_id
        JOIN academic_years year ON year.id = semester.academic_year_id
        JOIN academic_regulations regulation ON regulation.id = year.regulation_id
        JOIN programs program ON program.id = regulation.program_id
        JOIN departments department ON department.id = program.department_id
        JOIN campuses campus ON campus.id = department.campus_id"""
    faculty_gate = "PERFORM 1 FROM institutions WHERE id = NEW.institution_id FOR UPDATE;"
    assignment_gate = f"PERFORM 1 FROM institutions WHERE id = (SELECT institution_id FROM {FACULTY} WHERE id = NEW.faculty_id) FOR UPDATE;"

    guard(
        *TRIGGERS[0],
        """NEW.version <> 1 OR NOT EXISTS (
        SELECT 1 FROM departments d JOIN campuses c ON c.id = d.campus_id
        WHERE d.id = NEW.department_id AND c.institution_id = NEW.institution_id
    )""",
        "Faculty must belong to the institution",
        lock=faculty_gate,
    )
    guard(
        *TRIGGERS[1],
        f"""NEW.id <> OLD.id OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
      OR NEW.department_id <> OLD.department_id OR NEW.staff_number <> OLD.staff_number
      OR NEW.created_at <> OLD.created_at OR NEW.version <> OLD.version + 1
      OR (OLD.active AND NOT NEW.active AND EXISTS (
        SELECT 1 FROM {ALLOCATIONS} a WHERE a.faculty_id = OLD.id AND a.cancelled_at IS NULL AND a.ends_on >= CURRENT_DATE
      ))""",
        "Faculty identity and current allocations must be preserved",
        lock=faculty_gate,
    )
    guard(*TRIGGERS[2], "TRUE", "Faculty records retain their teaching history")

    guard(
        *TRIGGERS[3],
        f"""NEW.version <> 1 OR NEW.cancelled_at IS NOT NULL OR NOT EXISTS (
        SELECT 1 FROM {offering_path}
        JOIN {FACULTY} f ON f.institution_id = campus.institution_id
        WHERE offering.id = NEW.offering_id AND f.id = NEW.faculty_id AND f.active
          AND NEW.starts_on >= semester.starts_on AND NEW.ends_on <= semester.ends_on
    ) OR EXISTS (
        SELECT 1 FROM {ALLOCATIONS} a WHERE a.offering_id = NEW.offering_id AND a.cancelled_at IS NULL
          AND a.starts_on <= NEW.ends_on AND a.ends_on >= NEW.starts_on
          AND (a.faculty_id = NEW.faculty_id OR (a.role = 'lead' AND NEW.role = 'lead'))
    ) OR EXISTS (
        SELECT 1 FROM {SESSIONS} own_class
        JOIN {SESSIONS} other_class ON other_class.session_date = own_class.session_date
          AND other_class.starts_at < own_class.ends_at AND other_class.ends_at > own_class.starts_at
        JOIN {ALLOCATIONS} a ON a.offering_id = other_class.offering_id
        WHERE own_class.offering_id = NEW.offering_id AND other_class.offering_id <> NEW.offering_id
          AND own_class.cancelled_at IS NULL AND other_class.cancelled_at IS NULL
          AND own_class.session_date BETWEEN NEW.starts_on AND NEW.ends_on
          AND other_class.session_date BETWEEN a.starts_on AND a.ends_on
          AND a.faculty_id = NEW.faculty_id AND a.cancelled_at IS NULL
    )""",
        "Invalid faculty allocation or timetable conflict",
        lock=assignment_gate,
    )
    guard(
        *TRIGGERS[4],
        f"""NEW.id <> OLD.id OR NEW.offering_id <> OLD.offering_id OR NEW.faculty_id <> OLD.faculty_id
      OR NEW.role <> OLD.role OR NEW.starts_on <> OLD.starts_on OR NEW.created_by <> OLD.created_by
      OR NEW.created_at <> OLD.created_at OR NEW.version <> OLD.version + 1 OR OLD.cancelled_at IS NOT NULL
      OR (NEW.cancelled_at IS NULL AND NEW.ends_on >= OLD.ends_on)
      OR (NEW.cancelled_at IS NOT NULL AND NEW.ends_on <> OLD.ends_on)
      OR EXISTS (
        SELECT 1 FROM {SESSIONS} s WHERE s.offering_id = OLD.offering_id AND s.cancelled_at IS NULL
          AND s.session_date BETWEEN OLD.starts_on AND OLD.ends_on AND s.session_date <= CURRENT_DATE
          AND (NEW.cancelled_at IS NOT NULL OR s.session_date > NEW.ends_on)
      )""",
        "Faculty allocation changes must preserve completed teaching dates",
        lock=assignment_gate,
    )
    guard(*TRIGGERS[5], "TRUE", "Faculty allocations retain their teaching history")

    for table, event, name in TRIGGERS[6:]:
        eligible = "NEW.cancelled_at IS NULL"
        if event == "update":
            eligible += """ AND (NEW.offering_id <> OLD.offering_id OR NEW.session_date <> OLD.session_date
                OR NEW.starts_at <> OLD.starts_at OR NEW.ends_at <> OLD.ends_at OR OLD.cancelled_at IS NOT NULL)"""
        schedule_gate = f"""IF {eligible} THEN
            PERFORM 1 FROM institutions WHERE id = (
                SELECT campus.institution_id FROM {offering_path} WHERE offering.id = NEW.offering_id
            ) FOR UPDATE;
        END IF;"""
        guard(
            table,
            event,
            name,
            f"""{eligible} AND EXISTS (
            SELECT 1 FROM {ALLOCATIONS} own_allocation
            JOIN {ALLOCATIONS} other_allocation ON other_allocation.faculty_id = own_allocation.faculty_id
            JOIN {SESSIONS} s ON s.offering_id = other_allocation.offering_id
            WHERE own_allocation.offering_id = NEW.offering_id AND other_allocation.offering_id <> NEW.offering_id
              AND own_allocation.cancelled_at IS NULL AND other_allocation.cancelled_at IS NULL AND s.cancelled_at IS NULL
              AND NEW.session_date BETWEEN own_allocation.starts_on AND own_allocation.ends_on
              AND NEW.session_date BETWEEN other_allocation.starts_on AND other_allocation.ends_on
              AND s.session_date = NEW.session_date AND s.starts_at < NEW.ends_at AND s.ends_at > NEW.starts_at
        )""",
            "The allocated faculty member already has a teaching session",
            lock=schedule_gate,
        )


def guard(table, event, name, invalid, message, *, lock=""):
    if postgres():
        row = "OLD" if event == "delete" else "NEW"
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                {lock}
                IF {invalid} THEN
                    RAISE EXCEPTION '{message}' USING ERRCODE = '23514';
                END IF;
                RETURN {row};
            END;
            $$
        """)
        op.execute(
            f"CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
        )
    else:
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} WHEN {invalid}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)


def downgrade() -> None:
    for table, _, name in reversed(TRIGGERS):
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(ALLOCATIONS)
    op.drop_table(FACULTY)

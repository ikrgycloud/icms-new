"""Publish curriculum course equivalencies.

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

EQUIVALENCIES = "curriculum_course_equivalencies"
REGISTRATIONS = "course_registrations"


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.add_column(
        "curricula",
        sa.Column(
            "equivalency_count",
            sa.Integer(),
            sa.CheckConstraint("equivalency_count BETWEEN 0 AND 200"),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_table(
        EQUIVALENCIES,
        sa.Column("curriculum_id", sa.String(36), primary_key=True),
        sa.Column("source_course_id", sa.String(36), sa.ForeignKey("courses.id"), primary_key=True),
        sa.Column("target_course_id", sa.String(36), nullable=False),
        sa.Column("source_code", sa.String(30), nullable=False),
        sa.Column("source_name", sa.String(200), nullable=False),
        sa.Column("source_program", sa.String(200), nullable=False),
        sa.ForeignKeyConstraint(
            ["curriculum_id", "target_course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        sa.CheckConstraint("source_course_id <> target_course_id"),
    )
    if postgres():
        scope = f"EXISTS (SELECT 1 FROM curricula c WHERE c.id = {EQUIVALENCIES}.curriculum_id)"
        op.execute(f"ALTER TABLE {EQUIVALENCIES} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {EQUIVALENCIES} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON {EQUIVALENCIES} USING ({scope}) WITH CHECK ({scope})")
    guard(
        EQUIVALENCIES,
        "insert",
        "curriculum_equivalency_insert",
        f"""NOT EXISTS (
        SELECT 1 FROM curricula v
        JOIN academic_regulations regulation ON regulation.id = v.regulation_id
        JOIN programs target_program ON target_program.id = regulation.program_id
        JOIN departments target_department ON target_department.id = target_program.department_id
        JOIN campuses target_campus ON target_campus.id = target_department.campus_id
        JOIN courses source_course ON source_course.id = NEW.source_course_id
        JOIN programs source_program ON source_program.id = source_course.program_id
        JOIN departments source_department ON source_department.id = source_program.department_id
        JOIN campuses source_campus ON source_campus.id = source_department.campus_id
        WHERE v.id = NEW.curriculum_id AND target_campus.institution_id = source_campus.institution_id
          AND NOT EXISTS (SELECT 1 FROM curriculum_courses c WHERE c.curriculum_id = v.id AND c.course_id = source_course.id)
          AND v.equivalency_count > (SELECT count(*) FROM {EQUIVALENCIES} e WHERE e.curriculum_id = v.id)
    )""",
        "The equivalent source must be a prior course from the same institution",
    )
    for event in ("update", "delete"):
        guard(
            EQUIVALENCIES,
            event,
            f"curriculum_equivalency_{event}",
            "TRUE",
            "Published equivalencies are immutable",
        )
    prerequisite_guards(accept_equivalencies=True)


def prerequisite_guards(*, accept_equivalencies):
    alternatives = ""
    if accept_equivalencies:
        alternatives = f"""OR EXISTS (
            SELECT 1 FROM {EQUIVALENCIES} equivalent
            WHERE equivalent.curriculum_id = target.curriculum_id
              AND equivalent.target_course_id = p.prerequisite_course_id
              AND equivalent.source_course_id = previous_offering.course_id
        )"""
    missing = f"""NEW.withdrawn_at IS NULL AND EXISTS (
        SELECT 1 FROM course_offerings target
        JOIN curriculum_prerequisites p ON p.curriculum_id = target.curriculum_id AND p.course_id = target.course_id
        JOIN student_records s ON s.id = NEW.student_id
        WHERE target.id = NEW.offering_id AND NOT EXISTS (
          SELECT 1 FROM course_results r
          JOIN course_result_batches b ON b.id = r.batch_id AND b.offering_id = r.offering_id
          JOIN course_offerings previous_offering ON previous_offering.id = r.offering_id
          WHERE r.student_id = s.id AND r.outcome = 'passed' AND b.published_at IS NOT NULL
            AND b.group_id = s.group_id AND b.institution_id = s.institution_id
            AND (previous_offering.course_id = p.prerequisite_course_id {alternatives})
        )
    )"""
    for event in ("insert", "update"):
        name = f"registration_prerequisite_{event}"
        drop_guard(REGISTRATIONS, name)
        guard(
            REGISTRATIONS,
            event,
            name,
            missing,
            "Published passing prerequisites are required for registration",
        )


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
        op.execute(
            f"CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
        )
    else:
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} WHEN {invalid}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)


def drop_guard(table, name):
    op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
    if postgres():
        op.execute(f"DROP FUNCTION {name}()")


def downgrade() -> None:
    prerequisite_guards(accept_equivalencies=False)
    for event in ("delete", "update", "insert"):
        drop_guard(EQUIVALENCIES, f"curriculum_equivalency_{event}")
    op.drop_table(EQUIVALENCIES)
    op.execute("ALTER TABLE curricula DROP COLUMN equivalency_count")

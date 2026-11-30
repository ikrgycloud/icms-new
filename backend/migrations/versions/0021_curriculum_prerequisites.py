"""Version course prerequisites with the curriculum.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

TABLE = "curriculum_prerequisites"
PREREQUISITE_TRIGGERS = tuple(
    (TABLE, event, f"curriculum_prerequisite_{event}") for event in ("insert", "update", "delete")
)
REGISTRATION_TRIGGERS = tuple(
    ("course_registrations", event, f"registration_prerequisite_{event}") for event in ("insert", "update")
)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.add_column(
        "curricula",
        sa.Column(
            "prerequisite_count",
            sa.Integer(),
            sa.CheckConstraint("prerequisite_count BETWEEN 0 AND 19900"),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_table(
        TABLE,
        sa.Column("curriculum_id", sa.String(36), primary_key=True),
        sa.Column("course_id", sa.String(36), primary_key=True),
        sa.Column("prerequisite_course_id", sa.String(36), primary_key=True),
        sa.ForeignKeyConstraint(
            ["curriculum_id", "course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        sa.ForeignKeyConstraint(
            ["curriculum_id", "prerequisite_course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        sa.CheckConstraint("course_id <> prerequisite_course_id"),
    )
    if postgres():
        scope = f"EXISTS (SELECT 1 FROM curricula c WHERE c.id = {TABLE}.curriculum_id)"
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON {TABLE} USING ({scope}) WITH CHECK ({scope})")

    guard(
        *PREREQUISITE_TRIGGERS[0],
        f"""
        NOT EXISTS (
            SELECT 1 FROM curricula c WHERE c.id = NEW.curriculum_id AND c.prerequisite_count > (
                SELECT count(*) FROM {TABLE} rules WHERE rules.curriculum_id = NEW.curriculum_id
            )
        ) OR EXISTS (
            WITH RECURSIVE reachable(course_id) AS (
                SELECT CAST(NEW.prerequisite_course_id AS TEXT)
                UNION
                SELECT CAST(rules.prerequisite_course_id AS TEXT) FROM {TABLE} rules
                JOIN reachable p ON p.course_id = rules.course_id
                WHERE rules.curriculum_id = NEW.curriculum_id
            )
            SELECT 1 FROM reachable WHERE course_id = NEW.course_id
        )
    """,
        "Prerequisites must fit the published curriculum and cannot form a cycle",
    )
    for trigger in PREREQUISITE_TRIGGERS[1:]:
        guard(*trigger, "TRUE", "Published curriculum prerequisites are immutable")

    missing = f"""NEW.withdrawn_at IS NULL AND EXISTS (
        SELECT 1 FROM course_offerings target
        JOIN {TABLE} p ON p.curriculum_id = target.curriculum_id AND p.course_id = target.course_id
        JOIN student_records s ON s.id = NEW.student_id
        WHERE target.id = NEW.offering_id AND NOT EXISTS (
          SELECT 1 FROM course_results r
          JOIN course_result_batches b ON b.id = r.batch_id AND b.offering_id = r.offering_id
          JOIN course_offerings previous_offering ON previous_offering.id = r.offering_id
          WHERE r.student_id = s.id AND r.outcome = 'passed' AND b.published_at IS NOT NULL
            AND b.group_id = s.group_id AND b.institution_id = s.institution_id
            AND previous_offering.course_id = p.prerequisite_course_id
        )
    )"""
    for trigger in REGISTRATION_TRIGGERS:
        guard(*trigger, missing, "Published passing prerequisites are required for registration")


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


def downgrade() -> None:
    for table, _, name in (*REGISTRATION_TRIGGERS, *PREREQUISITE_TRIGGERS):
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(TABLE)
    op.execute("ALTER TABLE curricula DROP COLUMN prerequisite_count")

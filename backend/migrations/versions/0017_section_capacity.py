"""Section capacity for enrollment and reviewed placement changes.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

TABLE = "section_capacities"
PLACEMENT_TRIGGERS = (
    ("student_records", "INSERT", "student_initial_capacity_insert", "initial_section_id", "id"),
    (
        "student_records",
        "UPDATE OF initial_section_id",
        "student_initial_capacity_update",
        "initial_section_id",
        "id",
    ),
    ("student_current_placements", "INSERT", "student_placement_capacity_insert", "section_id", "student_id"),
    (
        "student_current_placements",
        "UPDATE OF section_id",
        "student_placement_capacity_update",
        "section_id",
        "student_id",
    ),
)
POLICY_TRIGGERS = (("INSERT", "section_capacity_insert"), ("UPDATE", "section_capacity_update"))


def postgres() -> bool:
    return op.get_context().dialect.name == "postgresql"


def assigned(section, group, exclude_student=None):
    exclude = f"AND s.id <> {exclude_student}" if exclude_student else ""
    return f"""
        SELECT count(*) FROM student_records s
        LEFT JOIN student_current_placements p ON p.student_id = s.id
        WHERE s.group_id = {group} AND COALESCE(p.section_id, s.initial_section_id) = {section} {exclude}
    """


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("section_id", sa.String(36), sa.ForeignKey("academic_sections.id"), primary_key=True),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("capacity", sa.Integer()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        sa.CheckConstraint("capacity IS NULL OR capacity > 0"),
        sa.CheckConstraint("version >= 1"),
    )
    if postgres():
        scope = "group_id = current_setting('icms.group_id', true)"
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON {TABLE} USING ({scope}) WITH CHECK ({scope})")
    policy_guards()
    placement_guards()


def policy_guards() -> None:
    invalid_scope_or_count = f"""
        NOT EXISTS (
            SELECT 1 FROM academic_sections s
            JOIN academic_semesters t ON t.id = s.semester_id
            JOIN academic_years y ON y.id = t.academic_year_id
            JOIN academic_regulations r ON r.id = y.regulation_id
            JOIN programs p ON p.id = r.program_id
            JOIN departments d ON d.id = p.department_id
            JOIN campuses c ON c.id = d.campus_id
            JOIN institutions i ON i.id = c.institution_id
            WHERE s.id = NEW.section_id AND i.id = NEW.institution_id AND i.group_id = NEW.group_id
        ) OR (NEW.capacity IS NOT NULL AND NEW.capacity < ({assigned("NEW.section_id", "NEW.group_id")}))
    """
    for event, name in POLICY_TRIGGERS:
        invalid = invalid_scope_or_count + (
            " OR NEW.version <> 1"
            if event == "INSERT"
            else """
                OR NEW.section_id <> OLD.section_id OR NEW.group_id <> OLD.group_id
                OR NEW.institution_id <> OLD.institution_id OR NEW.version <> OLD.version + 1
            """
        )
        if postgres():
            op.execute(f"""
                CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    PERFORM 1 FROM academic_sections WHERE id = NEW.section_id FOR UPDATE;
                    IF {invalid} THEN
                        RAISE EXCEPTION 'Invalid section capacity or version' USING ERRCODE = '23514';
                    END IF;
                    RETURN NEW;
                END;
                $$
            """)
            op.execute(
                f"CREATE TRIGGER {name} BEFORE {event} ON {TABLE} FOR EACH ROW EXECUTE FUNCTION {name}()"
            )
        else:
            op.execute(f"""
                CREATE TRIGGER {name} BEFORE {event} ON {TABLE} WHEN {invalid}
                BEGIN SELECT RAISE(ABORT, 'Invalid section capacity or version'); END
            """)


def placement_guards() -> None:
    for table, event, name, section_column, student_column in PLACEMENT_TRIGGERS:
        target = f"NEW.{section_column}"
        student = f"NEW.{student_column}"
        group = (
            "NEW.group_id"
            if table == "student_records"
            else f"(SELECT s.group_id FROM student_records s WHERE s.id = {student})"
        )
        remaining = f"""
            EXISTS (
                SELECT 1 FROM {TABLE} cap
                WHERE cap.section_id = {target} AND cap.group_id = {group}
                  AND cap.capacity <= ({assigned(target, group, student)})
            )
        """
        if postgres():
            op.execute(f"""
                CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    IF {target} IS NOT NULL THEN
                        PERFORM 1 FROM academic_sections WHERE id = {target} FOR UPDATE;
                        IF {remaining} THEN
                            RAISE EXCEPTION 'Section capacity exhausted' USING ERRCODE = '23514';
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $$
            """)
            op.execute(
                f"CREATE TRIGGER {name} BEFORE {event} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
            )
        else:
            op.execute(f"""
                CREATE TRIGGER {name} BEFORE {event} ON {table} WHEN {target} IS NOT NULL AND {remaining}
                BEGIN SELECT RAISE(ABORT, 'Section capacity exhausted'); END
            """)


def downgrade() -> None:
    triggers = [(table, name) for table, _, name, _, _ in PLACEMENT_TRIGGERS]
    triggers.extend((TABLE, name) for _, name in POLICY_TRIGGERS)
    for table, name in triggers:
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(TABLE)

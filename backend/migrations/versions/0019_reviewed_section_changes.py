"""Reviewed individual section assignments and transfers.

Revision ID: 0019
Revises: 0018
"""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

TABLE = "student_section_changes"
PROJECTION = "student_current_placements"
PROJECTION_TRIGGERS = (f"{PROJECTION}_guard_insert", f"{PROJECTION}_guard_update")
CHANGE_TRIGGERS = tuple(f"section_change_guard_{event}" for event in ("insert", "update", "delete"))

ROLLOVER_MATCH = """
    SELECT 1 FROM academic_rollovers r
    JOIN academic_rollover_members m ON m.rollover_id = r.id AND m.student_id = NEW.student_id
    JOIN student_records s ON s.id = m.student_id AND s.group_id = r.group_id AND s.institution_id = r.institution_id
    LEFT JOIN student_current_placements p ON p.student_id = s.id
    LEFT JOIN academic_rollover_reversals v ON v.rollover_id = r.id AND v.applied_at IS NOT NULL
    WHERE r.id = NEW.rollover_id AND r.applied_at IS NOT NULL AND m.outcome IN ('eligible', 'exception')
      AND (
        (v.id IS NULL AND NEW.section_id = r.target_section_id AND COALESCE(p.section_id, s.initial_section_id) = r.source_section_id)
        OR (v.id IS NOT NULL AND NEW.section_id = r.source_section_id
            AND p.section_id = r.target_section_id AND p.rollover_id = r.id)
      )
"""


def postgres() -> bool:
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("student_id", sa.String(36), nullable=False),
        sa.Column("source_section_id", sa.String(36), sa.ForeignKey("academic_sections.id")),
        sa.Column("source_movement_id", sa.String(36)),
        sa.Column("target_section_id", sa.String(36), sa.ForeignKey("academic_sections.id"), nullable=False),
        sa.Column("reason", sa.String(600), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("closure_reason", sa.String(600)),
        sa.ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        sa.CheckConstraint("source_section_id IS NULL OR source_section_id <> target_section_id"),
        sa.CheckConstraint("source_section_id IS NOT NULL OR source_movement_id IS NULL"),
        sa.CheckConstraint("applied_at IS NULL OR closed_at IS NULL"),
        sa.CheckConstraint("(closed_at IS NULL) = (closure_reason IS NULL)"),
    )
    op.create_index("ix_student_section_changes", TABLE, ["student_id", "applied_at", "id"])
    if postgres():
        scope = "group_id = current_setting('icms.group_id', true)"
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON {TABLE} USING ({scope}) WITH CHECK ({scope})")
    change_projection(with_section_changes=True)
    install_change_guards()


def downgrade() -> None:
    if postgres():
        op.execute(f"ALTER TABLE {TABLE} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM {TABLE} WHERE applied_at IS NOT NULL) THEN
                    RAISE EXCEPTION 'Applied section changes require a data-preserving rollback';
                END IF;
            END $$
        """)
    elif op.get_bind().scalar(sa.text(f"SELECT 1 FROM {TABLE} WHERE applied_at IS NOT NULL LIMIT 1")):
        raise RuntimeError("Applied section changes require a data-preserving rollback")
    for name in CHANGE_TRIGGERS:
        drop_guard(TABLE, name)
    change_projection(with_section_changes=False)
    op.drop_table(TABLE)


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
        op.execute(f"""CREATE TRIGGER {name} BEFORE {event.upper()} ON {table}
                    WHEN {invalid} BEGIN SELECT RAISE(ABORT, '{message}'); END""")


def drop_guard(table, name):
    op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
    if postgres():
        op.execute(f"DROP FUNCTION {name}()")


def detach_projection_guards():
    if postgres():
        for name in PROJECTION_TRIGGERS:
            drop_guard(PROJECTION, name)
        return []
    # SQLite recreates the table to alter nullability. Temporarily detach triggers that use it.
    bind = op.get_bind()
    triggers = bind.execute(
        sa.text("""
        SELECT name, sql FROM sqlite_master
        WHERE type = 'trigger' AND (tbl_name = :table OR instr(lower(sql), :table) > 0)
        ORDER BY rowid
    """),
        {"table": PROJECTION},
    ).all()
    for name, _ in triggers:
        op.execute(f"DROP TRIGGER {bind.dialect.identifier_preparer.quote_identifier(name)}")
    return [statement for name, statement in triggers if name not in PROJECTION_TRIGGERS]


def change_projection(*, with_section_changes):
    existing_guards = detach_projection_guards()
    with op.batch_alter_table(PROJECTION) as batch:
        if with_section_changes:
            batch.alter_column("rollover_id", existing_type=sa.String(36), nullable=True)
            batch.add_column(sa.Column("section_change_id", sa.String(36)))
            batch.create_foreign_key("fk_current_section_change", TABLE, ["section_change_id"], ["id"])
            batch.create_check_constraint(
                "ck_current_placement_source", "(rollover_id IS NULL) <> (section_change_id IS NULL)"
            )
        else:
            batch.drop_constraint("ck_current_placement_source", type_="check")
            batch.drop_constraint("fk_current_section_change", type_="foreignkey")
            batch.drop_column("section_change_id")
            batch.alter_column("rollover_id", existing_type=sa.String(36), nullable=False)
    for statement in existing_guards:
        op.execute(statement)

    valid = f"EXISTS ({ROLLOVER_MATCH})"
    if with_section_changes:
        valid += f""" OR EXISTS (
            SELECT 1 FROM {TABLE} c
            JOIN student_records s ON s.id = c.student_id AND s.group_id = c.group_id AND s.institution_id = c.institution_id
            LEFT JOIN {PROJECTION} p ON p.student_id = s.id
            WHERE c.id = NEW.section_change_id AND c.student_id = NEW.student_id
              AND c.applied_at IS NOT NULL AND c.target_section_id = NEW.section_id
              AND COALESCE(c.source_section_id, '') = COALESCE(p.section_id, s.initial_section_id, '')
              AND COALESCE(c.source_movement_id, '') = COALESCE(p.section_change_id, p.rollover_id, '')
        )"""
    for event, name in zip(("insert", "update"), PROJECTION_TRIGGERS, strict=True):
        unchanged_student = "NEW.student_id <> OLD.student_id OR " if event == "update" else ""
        guard(PROJECTION, event, name, f"{unchanged_student}NOT ({valid})", "Invalid approved placement")


def install_change_guards():
    same_position = f"""EXISTS (
        SELECT 1 FROM student_records s LEFT JOIN {PROJECTION} p ON p.student_id = s.id
        WHERE s.id = NEW.student_id AND s.group_id = NEW.group_id AND s.institution_id = NEW.institution_id
          AND COALESCE(p.section_id, s.initial_section_id, '') = COALESCE(NEW.source_section_id, '')
          AND COALESCE(p.section_change_id, p.rollover_id, '') = COALESCE(NEW.source_movement_id, '')
    )"""
    target_scope = """EXISTS (
        SELECT 1 FROM academic_sections s
        JOIN academic_semesters t ON t.id = s.semester_id
        JOIN academic_years y ON y.id = t.academic_year_id
        JOIN academic_regulations r ON r.id = y.regulation_id
        JOIN programs p ON p.id = r.program_id
        JOIN departments d ON d.id = p.department_id
        JOIN campuses c ON c.id = d.campus_id
        JOIN institutions i ON i.id = c.institution_id
        WHERE s.id = NEW.target_section_id AND i.id = NEW.institution_id AND i.group_id = NEW.group_id
          AND (NEW.source_section_id IS NULL OR EXISTS (
            SELECT 1 FROM academic_sections prior_section
            WHERE prior_section.id = NEW.source_section_id AND prior_section.semester_id = s.semester_id
          ))
    )"""
    permitted_student = """COALESCE((
        SELECT target_status FROM student_standing_changes c
        WHERE c.student_id = NEW.student_id AND c.applied_version IS NOT NULL
        ORDER BY c.applied_version DESC LIMIT 1
    ), 'active') IN ('active', 'detained') AND NOT EXISTS (
        SELECT 1 FROM student_graduations g WHERE g.student_id = NEW.student_id AND g.awarded_at IS NOT NULL
    ) AND NOT EXISTS (
        SELECT 1 FROM course_registrations cr JOIN course_offerings o ON o.id = cr.offering_id
        WHERE cr.student_id = NEW.student_id AND o.section_id = NEW.source_section_id AND cr.withdrawn_at IS NULL
    )"""
    guard(
        TABLE,
        "insert",
        CHANGE_TRIGGERS[0],
        f"""
        NEW.applied_at IS NOT NULL OR NEW.closed_at IS NOT NULL OR NOT ({same_position})
        OR NOT ({target_scope}) OR NOT ({permitted_student}) OR NOT EXISTS (
            SELECT 1 FROM approval_requests a JOIN approval_templates t ON t.id = a.template_id
            WHERE a.id = NEW.id AND a.group_id = NEW.group_id AND a.institution_id = NEW.institution_id
              AND a.status = 'pending' AND t.key = 'section-placement'
        )
    """,
        "Section change has an invalid source, destination or review",
    )
    guard(
        TABLE,
        "update",
        CHANGE_TRIGGERS[1],
        f"""
        OLD.applied_at IS NOT NULL OR OLD.closed_at IS NOT NULL
        OR (NEW.applied_at IS NULL AND NEW.closed_at IS NULL)
        OR NEW.id <> OLD.id OR NEW.student_id <> OLD.student_id OR NEW.reason <> OLD.reason
        OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
        OR COALESCE(NEW.source_section_id, '') <> COALESCE(OLD.source_section_id, '')
        OR COALESCE(NEW.source_movement_id, '') <> COALESCE(OLD.source_movement_id, '')
        OR NEW.target_section_id <> OLD.target_section_id
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
        OR (NEW.applied_at IS NOT NULL AND (NOT ({same_position}) OR NOT ({permitted_student})))
    """,
        "Only an approved current section change can be applied or closed",
    )
    guard(TABLE, "delete", CHANGE_TRIGGERS[2], "TRUE", "Section change history is retained")

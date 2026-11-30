"""Connect reviewed readmissions to later-term placements.

Revision ID: 0020
Revises: 0019
"""

from importlib import import_module

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

previous = import_module("backend.migrations.versions.0019_reviewed_section_changes")
TABLE = "student_section_changes"
INDEX = "uq_applied_readmission_placement"


def upgrade() -> None:
    op.execute(
        f"ALTER TABLE {TABLE} ADD COLUMN readmission_id VARCHAR(36) REFERENCES student_standing_changes (id)"
    )
    applied = sa.text("applied_at IS NOT NULL AND readmission_id IS NOT NULL")
    op.create_index(
        INDEX, TABLE, ["readmission_id"], unique=True, postgresql_where=applied, sqlite_where=applied
    )
    for name in previous.CHANGE_TRIGGERS:
        previous.drop_guard(TABLE, name)
    install_readmission_guards()


def downgrade() -> None:
    if previous.postgres():
        op.execute(f"ALTER TABLE {TABLE} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"""
            DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM {TABLE} WHERE readmission_id IS NOT NULL) THEN
                    RAISE EXCEPTION 'Reviewed readmission placements require a data-preserving rollback';
                END IF;
            END $$
        """)
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    elif op.get_bind().scalar(sa.text(f"SELECT 1 FROM {TABLE} WHERE readmission_id IS NOT NULL LIMIT 1")):
        raise RuntimeError("Reviewed readmission placements require a data-preserving rollback")
    for name in previous.CHANGE_TRIGGERS:
        previous.drop_guard(TABLE, name)
    op.drop_index(INDEX, table_name=TABLE)
    op.execute(f"ALTER TABLE {TABLE} DROP COLUMN readmission_id")
    previous.install_change_guards()


def install_readmission_guards():
    same_position = """EXISTS (
        SELECT 1 FROM student_records s LEFT JOIN student_current_placements p ON p.student_id = s.id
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
            JOIN academic_semesters prior_term ON prior_term.id = prior_section.semester_id
            JOIN academic_years prior_year ON prior_year.id = prior_term.academic_year_id
            WHERE prior_section.id = NEW.source_section_id AND (
              (NEW.readmission_id IS NULL AND prior_term.id = t.id)
              OR (NEW.readmission_id IS NOT NULL AND prior_year.regulation_id = y.regulation_id
                  AND prior_term.ends_on < t.starts_on)
            )
          ))
    )"""
    permitted_student = f"""COALESCE((
        SELECT target_status FROM student_standing_changes c
        WHERE c.student_id = NEW.student_id AND c.applied_version IS NOT NULL
        ORDER BY c.applied_version DESC LIMIT 1
    ), 'active') IN ('active', 'detained') AND NOT EXISTS (
        SELECT 1 FROM student_graduations g WHERE g.student_id = NEW.student_id AND g.awarded_at IS NOT NULL
    ) AND NOT EXISTS (
        SELECT 1 FROM course_registrations cr JOIN course_offerings o ON o.id = cr.offering_id
        WHERE cr.student_id = NEW.student_id AND o.section_id = NEW.source_section_id AND cr.withdrawn_at IS NULL
    ) AND (NEW.readmission_id IS NULL OR (
        EXISTS (
            SELECT 1 FROM student_standing_changes r
            WHERE r.id = NEW.readmission_id AND r.student_id = NEW.student_id
              AND r.group_id = NEW.group_id AND r.institution_id = NEW.institution_id
              AND r.action = 'readmit' AND r.target_status = 'active'
              AND r.applied_version = (SELECT max(c.applied_version) FROM student_standing_changes c
                                      WHERE c.student_id = NEW.student_id)
        ) AND NOT EXISTS (
            SELECT 1 FROM {TABLE} other_change
            WHERE other_change.readmission_id = NEW.readmission_id AND other_change.applied_at IS NOT NULL
              AND other_change.id <> NEW.id
        )
    ))"""
    previous.guard(
        TABLE,
        "insert",
        previous.CHANGE_TRIGGERS[0],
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
    previous.guard(
        TABLE,
        "update",
        previous.CHANGE_TRIGGERS[1],
        f"""
        OLD.applied_at IS NOT NULL OR OLD.closed_at IS NOT NULL
        OR (NEW.applied_at IS NULL AND NEW.closed_at IS NULL)
        OR NEW.id <> OLD.id OR NEW.student_id <> OLD.student_id OR NEW.reason <> OLD.reason
        OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
        OR COALESCE(NEW.source_section_id, '') <> COALESCE(OLD.source_section_id, '')
        OR COALESCE(NEW.source_movement_id, '') <> COALESCE(OLD.source_movement_id, '')
        OR NEW.target_section_id <> OLD.target_section_id
        OR COALESCE(NEW.readmission_id, '') <> COALESCE(OLD.readmission_id, '')
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
        OR (NEW.applied_at IS NOT NULL AND (NOT ({same_position}) OR NOT ({target_scope}) OR NOT ({permitted_student})))
    """,
        "Only an approved current section change can be applied or closed",
    )
    previous.guard(TABLE, "delete", previous.CHANGE_TRIGGERS[2], "TRUE", "Section change history is retained")

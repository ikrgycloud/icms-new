"""Reviewed academic graduation and credit evidence.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

POLICY_TABLE = "graduation_policies"
AWARD_TABLE = "student_graduations"
TRIGGERS = (
    (POLICY_TABLE, "insert", "graduation_policy_insert_guard"),
    (POLICY_TABLE, "update", "graduation_policy_update_guard"),
    (AWARD_TABLE, "insert", "graduation_request_guard"),
    (AWARD_TABLE, "update", "graduation_award_guard"),
    (AWARD_TABLE, "delete", "graduation_history_guard"),
    ("course_registrations", "insert", "graduate_registration_insert_guard"),
    ("course_registrations", "update", "graduate_registration_update_guard"),
    ("student_current_placements", "insert", "graduate_placement_insert_guard"),
    ("student_current_placements", "update", "graduate_placement_update_guard"),
    ("student_standing_changes", "insert", "graduate_standing_insert_guard"),
    ("student_standing_changes", "update", "graduate_standing_update_guard"),
)


def upgrade() -> None:
    op.create_table(
        POLICY_TABLE,
        sa.Column("regulation_id", sa.String(36), sa.ForeignKey("academic_regulations.id"), primary_key=True),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("curriculum_id", sa.String(36), sa.ForeignKey("curricula.id"), nullable=False),
        sa.Column("credential", sa.String(160), nullable=False),
        sa.Column("minimum_credits", sa.Numeric(8, 2), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        sa.CheckConstraint("minimum_credits > 0"),
        sa.CheckConstraint("version > 0"),
    )
    op.create_table(
        AWARD_TABLE,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("source_section_id", sa.String(36), sa.ForeignKey("academic_sections.id"), nullable=False),
        sa.Column("curriculum_id", sa.String(36), sa.ForeignKey("curricula.id"), nullable=False),
        sa.Column("credential", sa.String(160), nullable=False),
        sa.Column("minimum_credits", sa.Numeric(8, 2), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("earned_credits", sa.Numeric(8, 2), nullable=False),
        sa.Column("courses", sa.JSON(), nullable=False),
        sa.Column("award_date", sa.Date(), nullable=False),
        sa.Column("awarded_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        sa.CheckConstraint("policy_version > 0"),
        sa.CheckConstraint("minimum_credits > 0 AND earned_credits >= minimum_credits"),
    )
    op.create_index("ix_graduation_student", AWARD_TABLE, ["student_id", "id"])
    op.create_index(
        "uq_student_graduation_award",
        AWARD_TABLE,
        ["student_id"],
        unique=True,
        postgresql_where=sa.text("awarded_at IS NOT NULL"),
        sqlite_where=sa.text("awarded_at IS NOT NULL"),
    )
    if postgres():
        scope = "group_id = current_setting('icms.group_id', true)"
        for table in (POLICY_TABLE, AWARD_TABLE):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({scope}) WITH CHECK ({scope})")
    install_guards()


def downgrade() -> None:
    for table, _, name in reversed(TRIGGERS):
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(AWARD_TABLE)
    op.drop_table(POLICY_TABLE)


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
        op.execute(
            f"CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
        )
    else:
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {table}
            WHEN {invalid}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)


def install_guards():
    invalid_policy_scope = """
        NOT EXISTS (
            SELECT 1 FROM curricula c
            JOIN academic_regulations r ON r.id = c.regulation_id
            JOIN programs p ON p.id = r.program_id
            JOIN departments d ON d.id = p.department_id
            JOIN campuses ca ON ca.id = d.campus_id
            JOIN institutions i ON i.id = ca.institution_id
            WHERE c.id = NEW.curriculum_id AND r.id = NEW.regulation_id
              AND i.id = NEW.institution_id AND i.group_id = NEW.group_id
        )
    """
    guard(*TRIGGERS[0], invalid_policy_scope, "Graduation policy has an invalid curriculum scope")
    guard(
        *TRIGGERS[1],
        invalid_policy_scope
        + """
        OR NEW.regulation_id <> OLD.regulation_id OR NEW.group_id <> OLD.group_id
        OR NEW.institution_id <> OLD.institution_id OR NEW.version <> OLD.version + 1
    """,
        "Graduation policy has an invalid scope or version",
    )

    current_placement = """
        EXISTS (
            SELECT 1 FROM student_records s
            LEFT JOIN student_current_placements p ON p.student_id = s.id
            WHERE s.id = NEW.student_id AND s.group_id = NEW.group_id AND s.institution_id = NEW.institution_id
              AND coalesce(p.section_id, s.initial_section_id) = NEW.source_section_id
        )
    """
    active_standing = """
        COALESCE((
            SELECT target_status FROM student_standing_changes c
            WHERE c.student_id = NEW.student_id AND c.applied_version IS NOT NULL
            ORDER BY c.applied_version DESC LIMIT 1
        ), 'active') = 'active'
        AND NOT EXISTS (
            SELECT 1 FROM student_standing_changes c JOIN approval_requests a ON a.id = c.id
            WHERE c.student_id = NEW.student_id AND c.applied_at IS NULL AND a.status IN ('pending', 'approved')
        )
    """
    awarded = """
        EXISTS (SELECT 1 FROM student_graduations g WHERE g.student_id = NEW.student_id AND g.awarded_at IS NOT NULL)
    """
    guard(
        *TRIGGERS[2],
        f"""
        NEW.awarded_at IS NOT NULL OR {awarded} OR NOT ({current_placement}) OR NOT ({active_standing})
        OR NOT EXISTS (
            SELECT 1 FROM approval_requests a JOIN approval_templates t ON t.id = a.template_id
            WHERE a.id = NEW.id AND a.group_id = NEW.group_id AND a.institution_id = NEW.institution_id
              AND a.status = 'pending' AND t.key = 'graduation'
        )
        OR NOT EXISTS (
            SELECT 1 FROM academic_sections s
            JOIN academic_semesters t ON t.id = s.semester_id
            JOIN academic_years y ON y.id = t.academic_year_id
            JOIN graduation_policies g ON g.regulation_id = y.regulation_id
            WHERE s.id = NEW.source_section_id AND g.group_id = NEW.group_id AND g.institution_id = NEW.institution_id
              AND g.version = NEW.policy_version AND g.curriculum_id = NEW.curriculum_id
              AND g.credential = NEW.credential AND g.minimum_credits = NEW.minimum_credits
        )
    """,
        "Graduation request has stale policy, scope or standing",
    )
    guard(
        *TRIGGERS[3],
        f"""
        OLD.awarded_at IS NOT NULL OR NEW.awarded_at IS NULL OR {awarded}
        OR NEW.id <> OLD.id OR NEW.student_id <> OLD.student_id OR NEW.group_id <> OLD.group_id
        OR NEW.institution_id <> OLD.institution_id OR NEW.source_section_id <> OLD.source_section_id
        OR NEW.curriculum_id <> OLD.curriculum_id OR NEW.credential <> OLD.credential
        OR NEW.minimum_credits <> OLD.minimum_credits OR NEW.earned_credits <> OLD.earned_credits
        OR NEW.policy_version <> OLD.policy_version OR NEW.award_date <> OLD.award_date
        OR CAST(NEW.courses AS TEXT) <> CAST(OLD.courses AS TEXT)
        OR NOT ({current_placement}) OR NOT ({active_standing})
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
    """,
        "Only a current independently approved graduation can be awarded",
    )
    guard(*TRIGGERS[4], "TRUE", "Graduation history is retained")
    for trigger in TRIGGERS[5:7]:
        guard(*trigger, f"NEW.withdrawn_at IS NULL AND {awarded}", "Graduated students cannot register again")
    for trigger in TRIGGERS[7:]:
        guard(*trigger, awarded, "Graduated students retain their placement and standing")

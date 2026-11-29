"""Academic progression and rollover.

Revision ID: 0011
Revises: 0010
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "progression_policies",
        sa.Column("regulation_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("minimum_credits", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("credit_window", sa.String(length=12), nullable=False),
        sa.Column("maximum_backlogs", sa.Integer(), nullable=False),
        sa.Column("minimum_result_percent", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("require_attendance", sa.Boolean(), nullable=False),
        sa.Column("allow_exceptions", sa.Boolean(), nullable=False),
        sa.CheckConstraint("credit_window IN ('term', 'cumulative')"),
        sa.CheckConstraint("maximum_backlogs >= 0"),
        sa.CheckConstraint("minimum_credits >= 0"),
        sa.CheckConstraint("minimum_result_percent BETWEEN 0 AND 100"),
        sa.CheckConstraint("version > 0"),
        sa.ForeignKeyConstraint(
            ["regulation_id"],
            ["academic_regulations.id"],
        ),
        sa.PrimaryKeyConstraint("regulation_id"),
    )
    op.create_table(
        "academic_rollovers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("source_section_id", sa.String(length=36), nullable=False),
        sa.Column("target_section_id", sa.String(length=36), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
        sa.Column("student_count", sa.Integer(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("source_section_id <> target_section_id"),
        sa.CheckConstraint("student_count > 0"),
        sa.ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["source_section_id"],
            ["academic_sections.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target_section_id"],
            ["academic_sections.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "group_id", "institution_id"),
    )
    with op.batch_alter_table("academic_rollovers", schema=None) as batch_op:
        batch_op.create_index("ix_rollover_source", ["source_section_id"], unique=False)

    op.create_table(
        "academic_rollover_members",
        sa.Column("rollover_id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(length=12), nullable=False),
        sa.Column("credits", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("backlogs", sa.JSON(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("exception_reason", sa.String(length=600), nullable=True),
        sa.CheckConstraint("outcome IN ('eligible', 'held', 'exception')"),
        sa.CheckConstraint("credits >= 0"),
        sa.CheckConstraint("position > 0"),
        sa.ForeignKeyConstraint(
            ["rollover_id"],
            ["academic_rollovers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_records.id"],
        ),
        sa.PrimaryKeyConstraint("rollover_id", "student_id"),
        sa.UniqueConstraint("rollover_id", "position"),
    )
    with op.batch_alter_table("academic_rollover_members", schema=None) as batch_op:
        batch_op.create_index("ix_rollover_student", ["student_id", "rollover_id"], unique=False)

    op.create_table(
        "academic_rollover_reversals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("rollover_id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("institution_id", sa.String(length=36), nullable=False),
        sa.Column("reason", sa.String(length=600), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["rollover_id", "group_id", "institution_id"],
            ["academic_rollovers.id", "academic_rollovers.group_id", "academic_rollovers.institution_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("academic_rollover_reversals", schema=None) as batch_op:
        batch_op.create_index(
            "ix_rollover_applied_reversal",
            ["rollover_id"],
            unique=True,
            sqlite_where=sa.text("applied_at IS NOT NULL"),
            postgresql_where=sa.text("applied_at IS NOT NULL"),
        )
        batch_op.create_index("ix_rollover_reversal_attempts", ["rollover_id"], unique=False)

    op.create_table(
        "student_current_placements",
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("section_id", sa.String(length=36), nullable=False),
        sa.Column("rollover_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["rollover_id"],
            ["academic_rollovers.id"],
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["academic_sections.id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_records.id"],
        ),
        sa.PrimaryKeyConstraint("student_id"),
    )
    with op.batch_alter_table("student_current_placements", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_student_current_placements_section_id"), ["section_id"], unique=False
        )

    install_scope_and_guards()


def downgrade() -> None:
    for table, events in GUARDS.items():
        for event in events:
            drop_guard(table, event)
    restore_registration_scope()
    with op.batch_alter_table("student_current_placements", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_student_current_placements_section_id"))

    op.drop_table("student_current_placements")
    with op.batch_alter_table("academic_rollover_reversals", schema=None) as batch_op:
        batch_op.drop_index("ix_rollover_reversal_attempts")
        batch_op.drop_index(
            "ix_rollover_applied_reversal",
            sqlite_where=sa.text("applied_at IS NOT NULL"),
            postgresql_where=sa.text("applied_at IS NOT NULL"),
        )

    op.drop_table("academic_rollover_reversals")
    with op.batch_alter_table("academic_rollover_members", schema=None) as batch_op:
        batch_op.drop_index("ix_rollover_student")

    op.drop_table("academic_rollover_members")
    with op.batch_alter_table("academic_rollovers", schema=None) as batch_op:
        batch_op.drop_index("ix_rollover_source")

    op.drop_table("academic_rollovers")
    op.drop_table("progression_policies")


GUARDS = {
    "academic_rollovers": ("insert", "update", "delete"),
    "academic_rollover_members": ("insert", "update", "delete"),
    "academic_rollover_reversals": ("insert", "update", "delete"),
    "student_current_placements": ("insert", "update", "delete"),
    "course_registrations": ("insert", "update"),
}


def postgres():
    return op.get_context().dialect.name == "postgresql"


def guard(table, event, invalid, message):
    name = f"{table}_guard_{event}"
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


def drop_guard(table, event):
    name = f"{table}_guard_{event}"
    op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
    if postgres():
        op.execute(f"DROP FUNCTION {name}()")


def install_scope_and_guards():
    if postgres():
        group = "group_id = current_setting('icms.group_id', true)"
        policies = {
            "progression_policies": "EXISTS (SELECT 1 FROM academic_regulations r WHERE r.id = progression_policies.regulation_id)",
            "academic_rollovers": group,
            "academic_rollover_members": "EXISTS (SELECT 1 FROM academic_rollovers r WHERE r.id = academic_rollover_members.rollover_id)",
            "academic_rollover_reversals": group,
            "student_current_placements": "EXISTS (SELECT 1 FROM student_records s WHERE s.id = student_current_placements.student_id)",
        }
        for table, policy in policies.items():
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")
    review_guards()
    placement_guards()
    replace_registration_scope()


def review_guards():
    guard(
        "academic_rollovers",
        "insert",
        """
        NEW.applied_at IS NOT NULL OR NOT EXISTS (
            SELECT 1 FROM approval_requests a
            JOIN approval_templates p ON p.id = a.template_id AND p.group_id = a.group_id
            JOIN academic_sections s ON s.id = NEW.source_section_id
            JOIN academic_semesters m ON m.id = s.semester_id
            JOIN academic_years y ON y.id = m.academic_year_id
            JOIN academic_regulations r ON r.id = y.regulation_id
            JOIN programs pr ON pr.id = r.program_id
            JOIN departments d ON d.id = pr.department_id
            JOIN campuses c ON c.id = d.campus_id
            JOIN institutions i ON i.id = c.institution_id
            JOIN academic_sections ts ON ts.id = NEW.target_section_id
            JOIN academic_semesters tm ON tm.id = ts.semester_id
            JOIN academic_years ty ON ty.id = tm.academic_year_id
            WHERE a.id = NEW.id AND a.group_id = NEW.group_id AND a.institution_id = NEW.institution_id
              AND a.status = 'pending' AND p.key = 'academic-rollover'
              AND i.id = NEW.institution_id AND i.group_id = NEW.group_id
              AND ty.regulation_id = y.regulation_id AND tm.starts_on > m.ends_on
        )
    """,
        "Invalid rollover source, destination or approval",
    )
    guard(
        "academic_rollovers",
        "update",
        """
        OLD.applied_at IS NOT NULL OR NEW.applied_at IS NULL OR NEW.id <> OLD.id
        OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
        OR NEW.source_section_id <> OLD.source_section_id OR NEW.target_section_id <> OLD.target_section_id
        OR NEW.student_count <> OLD.student_count OR CAST(NEW.policy AS TEXT) <> CAST(OLD.policy AS TEXT)
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
        OR NEW.student_count <> (SELECT COUNT(*) FROM academic_rollover_members m WHERE m.rollover_id = NEW.id)
    """,
        "Only a complete approved rollover can be applied",
    )
    guard(
        "academic_rollover_members",
        "insert",
        """
        (NEW.outcome = 'exception') <> (NEW.exception_reason IS NOT NULL) OR NOT EXISTS (
            SELECT 1 FROM academic_rollovers r
            JOIN approval_requests a ON a.id = r.id
            JOIN student_records s ON s.id = NEW.student_id AND s.group_id = r.group_id AND s.institution_id = r.institution_id
            LEFT JOIN student_current_placements p ON p.student_id = s.id
            WHERE r.id = NEW.rollover_id AND a.status = 'pending' AND r.applied_at IS NULL
              AND NEW.position <= r.student_count AND r.source_section_id = COALESCE(p.section_id, s.initial_section_id)
        )
    """,
        "Invalid rollover student or snapshot",
    )
    guard(
        "academic_rollover_reversals",
        "insert",
        """
        NEW.applied_at IS NOT NULL OR NOT EXISTS (
            SELECT 1 FROM academic_rollovers r
            JOIN approval_requests a ON a.id = NEW.id AND a.group_id = r.group_id AND a.institution_id = r.institution_id
            JOIN approval_templates t ON t.id = a.template_id AND t.group_id = a.group_id
            WHERE r.id = NEW.rollover_id AND r.applied_at IS NOT NULL
              AND r.group_id = NEW.group_id AND r.institution_id = NEW.institution_id
              AND a.status = 'pending' AND t.key = 'rollover-reversal'
        )
    """,
        "A reversal requires a pending review of an applied rollover",
    )
    guard(
        "academic_rollover_reversals",
        "update",
        """
        OLD.applied_at IS NOT NULL OR NEW.applied_at IS NULL OR NEW.id <> OLD.id
        OR NEW.rollover_id <> OLD.rollover_id OR NEW.group_id <> OLD.group_id
        OR NEW.institution_id <> OLD.institution_id OR NEW.reason <> OLD.reason
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
    """,
        "Only an approved reversal can be applied",
    )
    for table in ("academic_rollovers", "academic_rollover_members", "academic_rollover_reversals"):
        guard(table, "delete", "TRUE", "Rollover history is retained")
    guard("academic_rollover_members", "update", "TRUE", "Rollover snapshots are immutable")


def placement_guards():
    matching_move = """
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
    guard(
        "student_current_placements", "insert", f"NOT EXISTS ({matching_move})", "Invalid approved placement"
    )
    guard(
        "student_current_placements",
        "update",
        f"NEW.student_id <> OLD.student_id OR NOT EXISTS ({matching_move})",
        "Invalid approved placement update",
    )
    guard("student_current_placements", "delete", "TRUE", "Current placement history is retained")


def replace_registration_scope():
    if postgres():
        op.execute("DROP TRIGGER registration_section_scope ON course_registrations")
        op.execute("DROP FUNCTION registration_section_scope()")
    else:
        for event in ("insert", "update"):
            op.execute(f"DROP TRIGGER registration_section_scope_{event}")
    effective_match = """
        SELECT 1 FROM course_offerings o
        JOIN student_records s ON s.id = NEW.student_id
        LEFT JOIN student_current_placements p ON p.student_id = s.id
        WHERE o.id = NEW.offering_id AND o.section_id = COALESCE(p.section_id, s.initial_section_id)
    """
    guard(
        "course_registrations",
        "insert",
        f"NOT EXISTS ({effective_match})",
        "Student placement must match the offering",
    )
    guard(
        "course_registrations",
        "update",
        f"NEW.offering_id <> OLD.offering_id OR NEW.student_id <> OLD.student_id OR "
        f"(NEW.withdrawn_at IS NULL AND NOT EXISTS ({effective_match}))",
        "Current placement must match an active registration",
    )


def restore_registration_scope():
    original_match = """
        SELECT 1 FROM course_offerings o
        JOIN student_records s ON s.initial_section_id = o.section_id
        WHERE o.id = NEW.offering_id AND s.id = NEW.student_id
    """
    if postgres():
        op.execute(f"""
            CREATE FUNCTION registration_section_scope() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS ({original_match}) THEN
                    RAISE EXCEPTION 'Invalid academic association' USING ERRCODE = '23503';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER registration_section_scope BEFORE INSERT OR UPDATE ON course_registrations
            FOR EACH ROW EXECUTE FUNCTION registration_section_scope()
        """)
    else:
        for event in ("INSERT", "UPDATE"):
            op.execute(f"""
                CREATE TRIGGER registration_section_scope_{event.lower()} BEFORE {event} ON course_registrations
                WHEN NOT EXISTS ({original_match})
                BEGIN SELECT RAISE(ABORT, 'Invalid academic association'); END
            """)

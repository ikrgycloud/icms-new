"""Internal assessments and results.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TABLES = ("internal_assessments", "assessment_marks", "assessment_markers", "assessment_reviews")
GUARDS = {
    "internal_assessments": ("insert", "update", "delete"),
    "assessment_marks": ("insert", "update", "delete"),
    "assessment_markers": ("insert", "update", "delete"),
    "assessment_reviews": ("insert", "update", "delete"),
}


def upgrade() -> None:
    op.create_table(
        "internal_assessments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("offering_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("assessment_date", sa.Date(), nullable=False),
        sa.Column("max_points", sa.Numeric(8, 2), nullable=False),
        sa.Column("grade_bands", sa.JSON(), nullable=False),
        sa.Column("roster_frozen", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("status", sa.String(16), server_default="draft", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        sa.ForeignKeyConstraint(["offering_id"], ["course_offerings.id"]),
        sa.UniqueConstraint("id", "group_id", "institution_id"),
        sa.UniqueConstraint("id", "offering_id"),
        sa.UniqueConstraint("offering_id", "title"),
        sa.CheckConstraint("(status = 'published') = (published_at IS NOT NULL)"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'published')"),
        sa.CheckConstraint("max_points > 0"),
        sa.CheckConstraint("version > 0"),
    )
    op.create_index(
        "ix_assessments_offering_date", "internal_assessments", ["offering_id", "assessment_date"]
    )
    op.create_table(
        "assessment_marks",
        sa.Column("assessment_id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), primary_key=True),
        sa.Column("offering_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("points", sa.Numeric(8, 2)),
        sa.ForeignKeyConstraint(
            ["assessment_id", "offering_id"], ["internal_assessments.id", "internal_assessments.offering_id"]
        ),
        sa.ForeignKeyConstraint(
            ["offering_id", "student_id"],
            ["course_registrations.offering_id", "course_registrations.student_id"],
        ),
        sa.CheckConstraint(
            "(status = 'scored' AND points IS NOT NULL AND points >= 0) OR "
            "(status IN ('unmarked', 'absent') AND points IS NULL)"
        ),
    )
    op.create_table(
        "assessment_markers",
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("internal_assessments.id"), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True),
    )
    op.create_table(
        "assessment_reviews",
        sa.Column("approval_id", sa.String(36), primary_key=True),
        sa.Column("assessment_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("submitted_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["approval_id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id", "group_id", "institution_id"],
            [
                "internal_assessments.id",
                "internal_assessments.group_id",
                "internal_assessments.institution_id",
            ],
        ),
        sa.UniqueConstraint("assessment_id", "submitted_version"),
        sa.CheckConstraint("submitted_version > 0"),
    )
    if postgres():
        for table in TABLES:
            policy = (
                """group_id = current_setting('icms.group_id', true)
                AND EXISTS (SELECT 1 FROM course_offerings o WHERE o.id = internal_assessments.offering_id)"""
                if table == "internal_assessments"
                else f"EXISTS (SELECT 1 FROM internal_assessments a WHERE a.id = {table}.assessment_id)"
            )
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")
    guard_assessments()
    guard_marks()
    guard_history()


def postgres():
    return op.get_context().dialect.name == "postgresql"


def guard(table, event, invalid, message):
    name = f"{table}_guard_{event}"
    if postgres():
        result = "OLD" if event == "delete" else "NEW"
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF {invalid} THEN
                    RAISE EXCEPTION '{message}' USING ERRCODE = '23514';
                END IF;
                RETURN {result};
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


def guard_assessments():
    table = "internal_assessments"
    guard(
        table,
        "insert",
        """
        NEW.status <> 'draft' OR NEW.roster_frozen OR NOT EXISTS (
            SELECT 1
            FROM course_offerings o
            JOIN academic_sections s ON s.id = o.section_id
            JOIN academic_semesters t ON t.id = s.semester_id
            JOIN academic_years y ON y.id = t.academic_year_id
            JOIN academic_regulations r ON r.id = y.regulation_id
            JOIN programs p ON p.id = r.program_id
            JOIN departments d ON d.id = p.department_id
            JOIN campuses c ON c.id = d.campus_id
            JOIN institutions i ON i.id = c.institution_id
            WHERE o.id = NEW.offering_id AND i.group_id = NEW.group_id AND i.id = NEW.institution_id
        )
    """,
        "Invalid assessment scope or initial state",
    )
    latest_status = """
        COALESCE((
            SELECT a.status FROM assessment_reviews r
            JOIN approval_requests a ON a.id = r.approval_id
            WHERE r.assessment_id = NEW.id
            ORDER BY r.submitted_version DESC LIMIT 1
        ), 'missing')
    """
    guard(
        table,
        "update",
        f"""
        OLD.status = 'published' OR NEW.id <> OLD.id OR NEW.offering_id <> OLD.offering_id
        OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
        OR (OLD.roster_frozen AND NOT NEW.roster_frozen)
        OR (OLD.status <> 'draft' AND (
            NEW.title <> OLD.title OR NEW.assessment_date <> OLD.assessment_date OR NEW.max_points <> OLD.max_points
            OR CAST(NEW.grade_bands AS TEXT) <> CAST(OLD.grade_bands AS TEXT)
        ))
        OR (NEW.max_points < OLD.max_points AND EXISTS (
            SELECT 1 FROM assessment_marks m WHERE m.assessment_id = NEW.id AND m.points > NEW.max_points
        ))
        OR (OLD.status <> NEW.status AND NOT (
            (OLD.status = 'draft' AND NEW.status = 'in_review' AND NEW.roster_frozen AND {latest_status} = 'pending')
            OR (OLD.status = 'in_review' AND NEW.status = 'draft' AND {latest_status} IN ('returned', 'rejected', 'cancelled'))
            OR (OLD.status = 'in_review' AND NEW.status = 'approved' AND {latest_status} = 'approved')
            OR (OLD.status = 'approved' AND NEW.status = 'published' AND {latest_status} = 'approved')
        ))
    """,
        "Invalid assessment change or published result",
    )
    guard(table, "delete", "OLD.status <> 'draft'", "Reviewed assessment records cannot be deleted")


def guard_marks():
    table = "assessment_marks"
    draft = """
        EXISTS (
            SELECT 1 FROM internal_assessments a
            WHERE a.id = NEW.assessment_id AND a.offering_id = NEW.offering_id AND a.status = 'draft'
                AND (NEW.points IS NULL OR NEW.points <= a.max_points)
        )
    """
    guard(
        table,
        "insert",
        f"""
        NOT {draft} OR NOT EXISTS (
            SELECT 1 FROM internal_assessments a
            JOIN course_registrations r ON r.offering_id = a.offering_id
            WHERE a.id = NEW.assessment_id AND NOT a.roster_frozen
                AND r.student_id = NEW.student_id AND r.withdrawn_at IS NULL
        )
    """,
        "Invalid or frozen assessment roster",
    )
    guard(
        table,
        "update",
        f"""
        NOT {draft} OR NEW.assessment_id <> OLD.assessment_id
        OR NEW.offering_id <> OLD.offering_id OR NEW.student_id <> OLD.student_id
    """,
        "Invalid or locked assessment mark",
    )
    guard(table, "delete", "TRUE", "Assessment roster snapshots cannot be deleted")


def guard_history():
    guard(
        "assessment_markers",
        "insert",
        """
        NOT EXISTS (
            SELECT 1 FROM internal_assessments a JOIN users u ON u.group_id = a.group_id
            WHERE a.id = NEW.assessment_id AND u.id = NEW.user_id AND a.status = 'draft'
        )
    """,
        "Invalid assessment mark author",
    )
    guard(
        "assessment_reviews",
        "insert",
        """
        NOT EXISTS (
            SELECT 1 FROM internal_assessments a
            JOIN approval_requests r ON r.id = NEW.approval_id AND r.group_id = a.group_id
            JOIN approval_templates t ON t.id = r.template_id AND t.group_id = r.group_id
            WHERE a.id = NEW.assessment_id AND a.status = 'draft' AND a.roster_frozen
                AND a.version = NEW.submitted_version AND r.status = 'pending' AND t.key = 'assessment-results'
        )
    """,
        "Invalid assessment approval request",
    )
    for table in ("assessment_markers", "assessment_reviews"):
        for event in ("update", "delete"):
            guard(table, event, "TRUE", "Assessment review history is immutable")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    if postgres():
        for table, events in GUARDS.items():
            for event in events:
                op.execute(f"DROP FUNCTION {table}_guard_{event}()")

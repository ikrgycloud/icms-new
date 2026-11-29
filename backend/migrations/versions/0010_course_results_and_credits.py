"""Course result snapshots and earned credits.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None
TABLES = ("course_result_batches", "course_results")


def upgrade() -> None:
    op.create_table(
        "course_result_batches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("offering_id", sa.String(36), nullable=False),
        sa.Column("group_id", sa.String(36), nullable=False),
        sa.Column("institution_id", sa.String(36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("student_count", sa.Integer(), nullable=False),
        sa.Column("policy", sa.JSON(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["offering_id"], ["course_offerings.id"]),
        sa.ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        sa.UniqueConstraint("id", "offering_id"),
        sa.UniqueConstraint("offering_id", "revision"),
        sa.CheckConstraint("revision > 0"),
        sa.CheckConstraint("student_count > 0"),
    )
    published = sa.text("published_at IS NOT NULL")
    op.create_index(
        "ix_course_result_published",
        "course_result_batches",
        ["offering_id"],
        unique=True,
        postgresql_where=published,
        sqlite_where=published,
    )
    op.create_table(
        "course_results",
        sa.Column("batch_id", sa.String(36), primary_key=True),
        sa.Column("student_id", sa.String(36), primary_key=True),
        sa.Column("offering_id", sa.String(36), nullable=False),
        sa.Column("roster_position", sa.Integer(), nullable=False),
        sa.Column("percentage", sa.Numeric(5, 2)),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("credits", sa.Numeric(6, 2), nullable=False),
        sa.ForeignKeyConstraint(
            ["batch_id", "offering_id"], ["course_result_batches.id", "course_result_batches.offering_id"]
        ),
        sa.ForeignKeyConstraint(
            ["offering_id", "student_id"],
            ["course_registrations.offering_id", "course_registrations.student_id"],
        ),
        sa.CheckConstraint("outcome IN ('passed', 'failed', 'incomplete')"),
        sa.CheckConstraint("(outcome = 'incomplete') = (percentage IS NULL)"),
        sa.CheckConstraint("percentage BETWEEN 0 AND 100"),
        sa.CheckConstraint("credits >= 0 AND (outcome = 'passed' OR credits = 0)"),
        sa.CheckConstraint("roster_position > 0"),
        sa.UniqueConstraint("batch_id", "roster_position"),
    )
    op.create_index("ix_course_results_student", "course_results", ["student_id", "batch_id"])
    if postgres():
        policies = (
            "group_id = current_setting('icms.group_id', true)",
            "EXISTS (SELECT 1 FROM course_result_batches b WHERE b.id = course_results.batch_id)",
        )
        for table, policy in zip(TABLES, policies):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")
    guard_results()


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


def guard_results():
    guard(
        "course_result_batches",
        "insert",
        """
        NEW.published_at IS NOT NULL OR NOT EXISTS (
            SELECT 1 FROM approval_requests r
            JOIN approval_templates t ON t.id = r.template_id AND t.group_id = r.group_id
            JOIN internal_assessments a ON a.group_id = r.group_id AND a.institution_id = r.institution_id
            WHERE r.id = NEW.id AND r.group_id = NEW.group_id AND r.institution_id = NEW.institution_id
              AND r.status = 'pending' AND t.key = 'course-completion'
              AND a.offering_id = NEW.offering_id AND a.status = 'published'
        )
    """,
        "Course results require a pending review and published assessment",
    )
    guard(
        "course_result_batches",
        "update",
        """
        OLD.published_at IS NOT NULL OR NEW.published_at IS NULL
        OR NEW.id <> OLD.id OR NEW.offering_id <> OLD.offering_id
        OR NEW.group_id <> OLD.group_id OR NEW.institution_id <> OLD.institution_id
        OR NEW.revision <> OLD.revision OR NEW.student_count <> OLD.student_count
        OR CAST(NEW.policy AS TEXT) <> CAST(OLD.policy AS TEXT)
        OR NOT EXISTS (SELECT 1 FROM approval_requests a WHERE a.id = NEW.id AND a.status = 'approved')
        OR NEW.student_count <> (SELECT COUNT(*) FROM course_results r WHERE r.batch_id = NEW.id)
    """,
        "Only an approved complete course batch can be published",
    )
    guard(
        "course_results",
        "insert",
        """
        NOT EXISTS (
            SELECT 1 FROM course_result_batches b
            JOIN course_registrations r ON r.offering_id = b.offering_id
            JOIN approval_requests a ON a.id = b.id
            JOIN course_offerings o ON o.id = b.offering_id
            JOIN curriculum_courses c ON c.curriculum_id = o.curriculum_id AND c.course_id = o.course_id
            WHERE b.id = NEW.batch_id AND b.offering_id = NEW.offering_id
              AND a.status = 'pending' AND b.published_at IS NULL
              AND r.student_id = NEW.student_id AND r.withdrawn_at IS NULL
              AND NEW.credits = CASE WHEN NEW.outcome = 'passed' THEN c.credits ELSE 0 END
              AND NEW.roster_position <= b.student_count
        )
    """,
        "Invalid course result or roster snapshot",
    )
    guard("course_result_batches", "delete", "TRUE", "Course result batches are retained")
    for event in ("update", "delete"):
        guard("course_results", event, "TRUE", "Course result rows are immutable")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    if postgres():
        for table in TABLES:
            for event in ("insert", "update", "delete"):
                op.execute(f"DROP FUNCTION {table}_guard_{event}()")

"""Versioned curriculum and course registration.

Revision ID: 0005
Revises: 0004
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "curricula",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("regulation_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("course_count", sa.Integer(), nullable=False),
        sa.Column("published_by", sa.String(length=36), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("course_count BETWEEN 1 AND 200"),
        sa.ForeignKeyConstraint(
            ["published_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["regulation_id"],
            ["academic_regulations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("regulation_id", "version"),
    )
    op.create_table(
        "curriculum_courses",
        sa.Column("curriculum_id", sa.String(length=36), nullable=False),
        sa.Column("course_id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("credits", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("required", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.CheckConstraint("credits >= 0"),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
        ),
        sa.ForeignKeyConstraint(
            ["curriculum_id"],
            ["curricula.id"],
        ),
        sa.PrimaryKeyConstraint("curriculum_id", "course_id"),
    )
    op.create_table(
        "course_offerings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("section_id", sa.String(length=36), nullable=False),
        sa.Column("curriculum_id", sa.String(length=36), nullable=False),
        sa.Column("course_id", sa.String(length=36), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("registration_open", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("capacity BETWEEN 1 AND 5000"),
        sa.CheckConstraint("version > 0"),
        sa.ForeignKeyConstraint(
            ["curriculum_id", "course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["academic_sections.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("section_id", "course_id"),
    )
    op.create_table(
        "course_registrations",
        sa.Column("offering_id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("withdrawn_at IS NULL OR withdrawn_at >= registered_at"),
        sa.ForeignKeyConstraint(
            ["offering_id"],
            ["course_offerings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_records.id"],
        ),
        sa.PrimaryKeyConstraint("offering_id", "student_id"),
    )
    with op.batch_alter_table("course_registrations", schema=None) as batch_op:
        batch_op.create_index("ix_course_registrations_roster", ["offering_id", "withdrawn_at"], unique=False)

    policies = {
        "curricula": "EXISTS (SELECT 1 FROM academic_regulations r WHERE r.id = curricula.regulation_id)",
        "curriculum_courses": "EXISTS (SELECT 1 FROM curricula c WHERE c.id = curriculum_courses.curriculum_id)",
        "course_offerings": "EXISTS (SELECT 1 FROM academic_sections s WHERE s.id = course_offerings.section_id)",
        "course_registrations": "EXISTS (SELECT 1 FROM course_offerings o WHERE o.id = course_registrations.offering_id)",
    }
    if postgres():
        for table, policy in policies.items():
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({policy}) WITH CHECK ({policy})")

    match(
        "curriculum_courses",
        "curriculum_course_scope",
        """
        SELECT 1 FROM curricula v
        JOIN academic_regulations r ON r.id = v.regulation_id
        JOIN courses c ON c.program_id = r.program_id
        WHERE v.id = NEW.curriculum_id AND c.id = NEW.course_id
          AND v.course_count > (SELECT COUNT(*) FROM curriculum_courses x WHERE x.curriculum_id = v.id)
    """,
    )
    match(
        "course_offerings",
        "offering_curriculum_scope",
        """
        SELECT 1 FROM academic_sections s
        JOIN academic_semesters m ON m.id = s.semester_id
        JOIN academic_years y ON y.id = m.academic_year_id
        JOIN curricula v ON v.regulation_id = y.regulation_id
        WHERE s.id = NEW.section_id AND v.id = NEW.curriculum_id
    """,
    )
    match(
        "course_registrations",
        "registration_section_scope",
        """
        SELECT 1 FROM course_offerings o
        JOIN student_records s ON s.initial_section_id = o.section_id
        WHERE o.id = NEW.offering_id AND s.id = NEW.student_id
    """,
    )
    for table in ("curricula", "curriculum_courses"):
        immutable(table)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def match(table, name, matching_rows):
    if postgres():
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS ({matching_rows}) THEN
                    RAISE EXCEPTION 'Invalid academic association' USING ERRCODE = '23503';
                END IF;
                RETURN NEW;
            END;
            $$
        """)
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE INSERT OR UPDATE ON {table}
            FOR EACH ROW EXECUTE FUNCTION {name}()
        """)
    else:
        for event in ("INSERT", "UPDATE"):
            op.execute(f"""
                CREATE TRIGGER {name}_{event.lower()} BEFORE {event} ON {table}
                WHEN NOT EXISTS ({matching_rows})
                BEGIN SELECT RAISE(ABORT, 'Invalid academic association'); END
            """)


def immutable(table):
    name = f"{table}_published"
    if postgres():
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'Published curricula are immutable' USING ERRCODE = '23514'; END;
            $$
        """)
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION {name}()
        """)
    else:
        for event in ("UPDATE", "DELETE"):
            op.execute(f"""
                CREATE TRIGGER {name}_{event.lower()} BEFORE {event} ON {table}
                BEGIN SELECT RAISE(ABORT, 'Published curricula are immutable'); END
            """)


def downgrade() -> None:
    with op.batch_alter_table("course_registrations", schema=None) as batch_op:
        batch_op.drop_index("ix_course_registrations_roster")

    op.drop_table("course_registrations")
    op.drop_table("course_offerings")
    op.drop_table("curriculum_courses")
    op.drop_table("curricula")

    if postgres():
        for name in (
            "curricula_published",
            "curriculum_courses_published",
            "curriculum_course_scope",
            "offering_curriculum_scope",
            "registration_section_scope",
        ):
            op.execute(f"DROP FUNCTION {name}()")

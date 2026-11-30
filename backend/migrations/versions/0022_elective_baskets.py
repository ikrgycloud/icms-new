"""Publish elective baskets and enforce per-section choices.

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

BASKETS = "elective_baskets"
MEMBERS = "elective_basket_courses"
REGISTRATIONS = "course_registrations"
TRIGGERS = [
    (table, event, f"{table}_limit_{event}")
    for table in (BASKETS, MEMBERS, REGISTRATIONS)
    for event in (("insert", "update") if table == REGISTRATIONS else ("insert", "update", "delete"))
]


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.add_column(
        "curricula",
        sa.Column(
            "basket_count",
            sa.Integer(),
            sa.CheckConstraint("basket_count BETWEEN 0 AND 100"),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_table(
        BASKETS,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("curriculum_id", sa.String(36), sa.ForeignKey("curricula.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("minimum_passes", sa.Integer(), nullable=False),
        sa.Column("maximum_per_section", sa.Integer(), nullable=False),
        sa.Column("course_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("curriculum_id", "id"),
        sa.UniqueConstraint("curriculum_id", "name"),
        sa.CheckConstraint("course_count BETWEEN 2 AND 200"),
        sa.CheckConstraint("minimum_passes BETWEEN 1 AND course_count"),
        sa.CheckConstraint("maximum_per_section BETWEEN 1 AND course_count"),
    )
    op.create_table(
        MEMBERS,
        sa.Column("curriculum_id", sa.String(36), primary_key=True),
        sa.Column("course_id", sa.String(36), primary_key=True),
        sa.Column("basket_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(
            ["curriculum_id", "course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        sa.ForeignKeyConstraint(
            ["curriculum_id", "basket_id"], ["elective_baskets.curriculum_id", "elective_baskets.id"]
        ),
    )
    op.create_index("ix_elective_basket_courses_basket_id", MEMBERS, ["basket_id"])
    if postgres():
        for table in (BASKETS, MEMBERS):
            scope = f"EXISTS (SELECT 1 FROM curricula c WHERE c.id = {table}.curriculum_id)"
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({scope}) WITH CHECK ({scope})")
    basket_insert = """NOT EXISTS (
        SELECT 1 FROM curricula c WHERE c.id = NEW.curriculum_id AND c.basket_count > (
            SELECT count(*) FROM elective_baskets b WHERE b.curriculum_id = c.id
        )
    )"""
    member_insert = """NOT EXISTS (
        SELECT 1 FROM elective_baskets b JOIN curriculum_courses course ON course.curriculum_id = b.curriculum_id
        WHERE b.id = NEW.basket_id AND course.curriculum_id = NEW.curriculum_id AND course.course_id = NEW.course_id
          AND NOT course.required AND b.course_count > (
            SELECT count(*) FROM elective_basket_courses member WHERE member.basket_id = b.id
        )
    )"""
    basket_full = """NEW.withdrawn_at IS NULL AND EXISTS (
        SELECT 1 FROM course_offerings target
        JOIN elective_basket_courses member ON member.curriculum_id = target.curriculum_id AND member.course_id = target.course_id
        JOIN elective_baskets basket ON basket.id = member.basket_id
        WHERE target.id = NEW.offering_id AND basket.maximum_per_section <= (
            SELECT count(*) FROM course_registrations r
            JOIN course_offerings sibling ON sibling.id = r.offering_id
            JOIN elective_basket_courses c ON c.curriculum_id = sibling.curriculum_id AND c.course_id = sibling.course_id
            WHERE r.student_id = NEW.student_id AND r.withdrawn_at IS NULL AND sibling.id <> target.id
              AND sibling.section_id = target.section_id AND c.basket_id = basket.id
        )
    )"""
    for table, event, name in TRIGGERS:
        if table == REGISTRATIONS:
            guard(
                table,
                event,
                name,
                basket_full,
                "The active elective choice limit in this section has been reached",
            )
        elif event == "insert":
            invalid = basket_insert if table == BASKETS else member_insert
            guard(table, event, name, invalid, "The elective basket must fit its published curriculum")
        else:
            guard(table, event, name, "TRUE", "Published elective baskets and membership are immutable")


def guard(table, event, name, invalid, message):
    if postgres():
        row = "OLD" if event == "delete" else "NEW"
        lock = ""
        if table == REGISTRATIONS:
            lock = """IF NEW.withdrawn_at IS NULL THEN
                PERFORM 1 FROM student_records WHERE id = NEW.student_id FOR UPDATE;
            END IF;"""
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                {lock}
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
    for table, _, name in reversed(TRIGGERS):
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(MEMBERS)
    op.drop_table(BASKETS)
    op.execute("ALTER TABLE curricula DROP COLUMN basket_count")

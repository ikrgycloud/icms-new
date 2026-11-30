"""Publish faculty availability and weekly workload rules.

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

TABLE = "faculty_planning_policies"
TRIGGERS = tuple((event, f"faculty_planning_{event}") for event in ("insert", "update", "delete"))


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("faculty_id", sa.String(36), sa.ForeignKey("teaching_faculty.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("weekly_minutes_limit", sa.Integer()),
        sa.Column("weekly_windows", sa.JSON(), nullable=False),
        sa.Column("unavailable_dates", sa.JSON(), nullable=False),
        sa.Column("published_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("faculty_id", "version"),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("weekly_minutes_limit IS NULL OR weekly_minutes_limit BETWEEN 1 AND 10080"),
    )
    if postgres():
        scope = f"EXISTS (SELECT 1 FROM teaching_faculty faculty WHERE faculty.id = {TABLE}.faculty_id)"
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_scope ON {TABLE} USING ({scope}) WITH CHECK ({scope})")

    json_type = "json_typeof" if postgres() else "json_type"
    invalid = f"""{json_type}(NEW.weekly_windows) <> 'array' OR {json_type}(NEW.unavailable_dates) <> 'array'
        OR NOT EXISTS (SELECT 1 FROM teaching_faculty f WHERE f.id = NEW.faculty_id AND f.active)
        OR NEW.version <> (SELECT COALESCE(max(version), 0) + 1 FROM {TABLE} WHERE faculty_id = NEW.faculty_id)
        OR NEW.effective_on < COALESCE((SELECT max(effective_on) FROM {TABLE} WHERE faculty_id = NEW.faculty_id), NEW.effective_on)
    """
    lock = """PERFORM 1 FROM institutions WHERE id = (SELECT institution_id FROM teaching_faculty WHERE id = NEW.faculty_id) FOR UPDATE;"""
    guard(*TRIGGERS[0], invalid, "The faculty planning revision must follow the current version", lock=lock)
    for trigger in TRIGGERS[1:]:
        guard(*trigger, "TRUE", "Published faculty planning policies are immutable")


def guard(event, name, invalid, message, *, lock=""):
    if postgres():
        row = "OLD" if event == "delete" else "NEW"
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
            f"CREATE TRIGGER {name} BEFORE {event.upper()} ON {TABLE} FOR EACH ROW EXECUTE FUNCTION {name}()"
        )
    else:
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {TABLE} WHEN {invalid}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)


def downgrade() -> None:
    for _, name in reversed(TRIGGERS):
        op.execute(f"DROP TRIGGER {name} ON {TABLE}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(TABLE)

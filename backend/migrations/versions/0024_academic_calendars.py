"""Publish academic calendars and prevent holiday teaching conflicts.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

CALENDARS = "academic_calendar_revisions"
ENTRIES = "academic_calendar_entries"
YEARS = "academic_years"
SESSIONS = "teaching_sessions"
CALENDAR_TRIGGERS = tuple(
    (table, event, f"{table}_{event}")
    for table in (CALENDARS, ENTRIES)
    for event in ("insert", "update", "delete")
)
SESSION_TRIGGERS = tuple(
    (SESSIONS, event, f"teaching_session_holiday_{event}") for event in ("insert", "update")
)
YEAR_TRIGGER = (YEARS, "update", "academic_year_calendar_bounds")


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.create_table(
        CALENDARS,
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("year_id", sa.String(36), sa.ForeignKey(f"{YEARS}.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("entry_count", sa.Integer(), nullable=False),
        sa.Column("published_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("year_id", "version"),
        sa.CheckConstraint("version > 0"),
        sa.CheckConstraint("starts_on <= ends_on"),
        sa.CheckConstraint("entry_count BETWEEN 0 AND 200"),
    )
    op.create_table(
        ENTRIES,
        sa.Column("revision_id", sa.String(36), sa.ForeignKey(f"{CALENDARS}.id"), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("notes", sa.String(600)),
        sa.CheckConstraint("position BETWEEN 1 AND 200"),
        sa.CheckConstraint("starts_on <= ends_on"),
        sa.CheckConstraint("kind IN ('event', 'holiday', 'milestone', 'registration', 'examination')"),
        sa.UniqueConstraint("revision_id", "kind", "title", "starts_on", "ends_on"),
    )
    op.create_index("ix_academic_calendar_entries_start", ENTRIES, ["revision_id", "kind", "starts_on"])
    if postgres():
        for table, parent, parent_id in ((CALENDARS, YEARS, "year_id"), (ENTRIES, CALENDARS, "revision_id")):
            scope = f"EXISTS (SELECT 1 FROM {parent} p WHERE p.id = {table}.{parent_id})"
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(f"CREATE POLICY tenant_scope ON {table} USING ({scope}) WITH CHECK ({scope})")

    latest = f"SELECT max(latest.version) FROM {CALENDARS} latest WHERE latest.year_id = "
    session_path = """course_offerings offering
        JOIN academic_sections section ON section.id = offering.section_id
        JOIN academic_semesters semester ON semester.id = section.semester_id"""
    holiday_conflict = f"""EXISTS (
        SELECT 1 FROM {session_path}
        JOIN {CALENDARS} calendar ON calendar.year_id = semester.academic_year_id
        JOIN {ENTRIES} day ON day.revision_id = calendar.id
        WHERE offering.id = NEW.offering_id AND calendar.version = ({latest}calendar.year_id)
          AND day.kind = 'holiday' AND NEW.session_date BETWEEN day.starts_on AND day.ends_on
    )"""
    for table, event, name in SESSION_TRIGGERS:
        eligible = "NEW.cancelled_at IS NULL"
        if event == "update":
            eligible += " AND (NEW.offering_id <> OLD.offering_id OR NEW.session_date <> OLD.session_date OR OLD.cancelled_at IS NOT NULL)"
        lock = f"""IF {eligible} THEN
            PERFORM 1 FROM {YEARS} WHERE id = (
                SELECT semester.academic_year_id FROM {session_path} WHERE offering.id = NEW.offering_id
            ) FOR UPDATE;
        END IF;"""
        guard(
            table,
            event,
            name,
            f"{eligible} AND {holiday_conflict}",
            "A published holiday blocks teaching",
            lock=lock,
        )

    calendar_scope = f"""NOT EXISTS (
        SELECT 1 FROM {YEARS} year WHERE year.id = NEW.year_id AND year.active
          AND year.starts_on = NEW.starts_on AND year.ends_on = NEW.ends_on
          AND NEW.version = COALESCE(({latest}year.id), 0) + 1
    )"""
    entry_scope = f"""NOT EXISTS (
        SELECT 1 FROM {CALENDARS} calendar WHERE calendar.id = NEW.revision_id
          AND NEW.position <= calendar.entry_count AND NEW.starts_on >= calendar.starts_on AND NEW.ends_on <= calendar.ends_on
          AND calendar.version = ({latest}calendar.year_id)
          AND (NEW.kind <> 'holiday' OR NOT EXISTS (
              SELECT 1 FROM {session_path}
              JOIN {SESSIONS} meeting ON meeting.offering_id = offering.id
              WHERE semester.academic_year_id = calendar.year_id AND meeting.cancelled_at IS NULL
                AND meeting.session_date BETWEEN NEW.starts_on AND NEW.ends_on
          ))
    )"""
    for table, event, name in CALENDAR_TRIGGERS:
        if event != "insert":
            guard(table, event, name, "TRUE", "Published academic calendars are immutable")
        elif table == CALENDARS:
            guard(
                table,
                event,
                name,
                calendar_scope,
                "Invalid academic calendar revision",
                lock=f"PERFORM 1 FROM {YEARS} WHERE id = NEW.year_id FOR UPDATE;",
            )
        else:
            guard(
                table,
                event,
                name,
                entry_scope,
                "Calendar entries must fit the active revision and teaching dates",
                lock=f"PERFORM 1 FROM {YEARS} WHERE id = (SELECT year_id FROM {CALENDARS} WHERE id = NEW.revision_id) FOR UPDATE;",
            )

    guard(
        *YEAR_TRIGGER,
        f"""(NEW.starts_on <> OLD.starts_on OR NEW.ends_on <> OLD.ends_on) AND EXISTS (
        SELECT 1 FROM {CALENDARS} calendar JOIN {ENTRIES} entry ON entry.revision_id = calendar.id
        WHERE calendar.year_id = NEW.id AND calendar.version = ({latest}NEW.id)
          AND (entry.starts_on < NEW.starts_on OR entry.ends_on > NEW.ends_on)
    )""",
        "These dates would exclude entries in the current academic calendar",
    )


def guard(table, event, name, invalid, message, *, lock=""):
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
            f"CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()"
        )
    else:
        op.execute(f"""
            CREATE TRIGGER {name} BEFORE {event.upper()} ON {table} WHEN {invalid}
            BEGIN SELECT RAISE(ABORT, '{message}'); END
        """)


def downgrade() -> None:
    for table, _, name in (YEAR_TRIGGER, *SESSION_TRIGGERS, *CALENDAR_TRIGGERS):
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.drop_table(ENTRIES)
    op.drop_table(CALENDARS)

"""Classify teaching spaces and protect laboratory and room capacity bookings.

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

ROOMS = "campus_rooms"
MEETINGS = "teaching_sessions"
OFFERINGS = "course_offerings"
ROOM_TRIGGER = (ROOMS, "update", "room_scheduled_space_update")
OFFERING_TRIGGER = (OFFERINGS, "update", "offering_scheduled_space_update")
MEETING_TRIGGERS = tuple(
    (MEETINGS, event, f"session_teaching_space_{event}") for event in ("insert", "update")
)


def postgres():
    return op.get_context().dialect.name == "postgresql"


def upgrade() -> None:
    op.add_column(
        ROOMS,
        sa.Column(
            "room_kind",
            sa.String(12),
            sa.CheckConstraint("room_kind IN ('classroom', 'laboratory')"),
            nullable=False,
            server_default="classroom",
        ),
    )
    op.add_column(
        ROOMS,
        sa.Column(
            "room_capacity",
            sa.Integer(),
            sa.CheckConstraint(
                "(room_capacity IS NOT NULL AND room_capacity BETWEEN 1 AND 5000) OR (room_capacity IS NULL AND room_kind = 'classroom')"
            ),
        ),
    )
    op.add_column(
        MEETINGS,
        sa.Column(
            "session_kind",
            sa.String(12),
            sa.CheckConstraint("session_kind IN ('lecture', 'laboratory')"),
            nullable=False,
            server_default="lecture",
        ),
    )

    gate_room = """PERFORM 1 FROM institutions WHERE id = (
        SELECT institution_id FROM campuses WHERE id = NEW.campus_id
    ) FOR UPDATE;"""
    gate_offering = """PERFORM 1 FROM institutions WHERE id = (
        SELECT campus.institution_id FROM academic_sections section
        JOIN academic_semesters term ON term.id = section.semester_id
        JOIN academic_years year ON year.id = term.academic_year_id
        JOIN academic_regulations regulation ON regulation.id = year.regulation_id
        JOIN programs program ON program.id = regulation.program_id
        JOIN departments department ON department.id = program.department_id
        JOIN campuses campus ON campus.id = department.campus_id
        WHERE section.id = NEW.section_id
    ) FOR UPDATE;"""
    # IS DISTINCT FROM is available in PostgreSQL and in the supported SQLite release.
    room_changed = "(NEW.room_kind <> OLD.room_kind OR NEW.room_capacity IS DISTINCT FROM OLD.room_capacity)"
    guard(
        *ROOM_TRIGGER,
        f"""{room_changed} AND EXISTS (
        SELECT 1 FROM {MEETINGS} meeting JOIN {OFFERINGS} offering ON offering.id = meeting.offering_id
        WHERE meeting.room_id = OLD.id AND meeting.cancelled_at IS NULL AND meeting.session_date >= CURRENT_DATE
          AND ((meeting.session_kind = 'laboratory' AND NEW.room_kind <> 'laboratory')
            OR (NEW.room_capacity IS NOT NULL AND NEW.room_capacity < offering.capacity))
    )""",
        "Scheduled teaching requires this space type and capacity",
        lock=f"IF {room_changed} THEN {gate_room} END IF;",
    )

    guard(
        *OFFERING_TRIGGER,
        f"""NEW.capacity > OLD.capacity AND EXISTS (
        SELECT 1 FROM {MEETINGS} meeting JOIN {ROOMS} room ON room.id = meeting.room_id
        WHERE meeting.offering_id = OLD.id AND meeting.cancelled_at IS NULL AND meeting.session_date >= CURRENT_DATE
          AND room.room_capacity IS NOT NULL AND room.room_capacity < NEW.capacity
    )""",
        "Booked teaching spaces must fit the offering capacity",
        lock=f"IF NEW.capacity > OLD.capacity THEN {gate_offering} END IF;",
    )

    for table, event, name in MEETING_TRIGGERS:
        relevant = "NEW.cancelled_at IS NULL"
        if event == "update":
            relevant += """ AND (NEW.room_id <> OLD.room_id OR NEW.offering_id <> OLD.offering_id
                OR NEW.session_kind <> OLD.session_kind OR NEW.session_date <> OLD.session_date OR OLD.cancelled_at IS NOT NULL)"""
        lock = f"""IF {relevant} THEN
            PERFORM 1 FROM institutions WHERE id = (
                SELECT campus.institution_id FROM {ROOMS} room JOIN campuses campus ON campus.id = room.campus_id
                WHERE room.id = NEW.room_id
            ) FOR UPDATE;
        END IF;"""
        guard(
            table,
            event,
            name,
            f"""{relevant} AND NOT EXISTS (
            SELECT 1 FROM {ROOMS} room JOIN {OFFERINGS} offering ON offering.id = NEW.offering_id
            WHERE room.id = NEW.room_id AND (NEW.session_kind <> 'laboratory' OR room.room_kind = 'laboratory')
              AND (room.room_capacity IS NULL OR room.room_capacity >= offering.capacity)
        )""",
            "Choose a suitable teaching space with enough seats",
            lock=lock,
        )


def guard(table, event, name, invalid, message, *, lock=""):
    if postgres():
        op.execute(f"""
            CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                {lock}
                IF {invalid} THEN
                    RAISE EXCEPTION '{message}' USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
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
    for table, _, name in (*MEETING_TRIGGERS, OFFERING_TRIGGER, ROOM_TRIGGER):
        op.execute(f"DROP TRIGGER {name} ON {table}" if postgres() else f"DROP TRIGGER {name}")
        if postgres():
            op.execute(f"DROP FUNCTION {name}()")
    op.execute(f"ALTER TABLE {MEETINGS} DROP COLUMN session_kind")
    op.execute(f"ALTER TABLE {ROOMS} DROP COLUMN room_capacity")
    op.execute(f"ALTER TABLE {ROOMS} DROP COLUMN room_kind")

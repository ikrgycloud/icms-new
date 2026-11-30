from fastapi import HTTPException
from sqlalchemy import and_, or_, select

from backend.app.core.database import utcnow
from backend.app.directory.models import Room
from backend.app.teaching.models import Offering
from backend.app.teaching.scope import lock_institution
from backend.app.timetable.models import TeachingSession


def check_teaching_space(room, offering, session_kind):
    if session_kind == "laboratory" and room.room_kind != "laboratory":
        raise HTTPException(422, "Choose a laboratory for this session")
    if room.room_capacity is not None and room.room_capacity < offering.capacity:
        raise HTTPException(
            409, f"This teaching space has {room.room_capacity} seats. The offering has {offering.capacity}"
        )


def validate_room_change(session, path, values, *, current=None):
    if current is not None:
        lock_institution(session, path)
        session.refresh(current)
    kind = values.get("room_kind", current.room_kind if current else "classroom")
    capacity = values.get("room_capacity", current.room_capacity if current else None)
    if kind is None:
        raise HTTPException(422, "Choose a teaching space type")
    if kind == "laboratory" and capacity is None:
        raise HTTPException(422, "Set a seat capacity for the laboratory")
    if current is None:
        return
    incompatible = session.scalar(
        select(TeachingSession.id)
        .join(Offering)
        .where(
            TeachingSession.room_id == current.id,
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.session_date >= utcnow().date(),
            or_(
                and_(kind != "laboratory", TeachingSession.session_kind == "laboratory"),
                Offering.capacity > capacity if capacity is not None else False,
            ),
        )
        .limit(1)
    )
    if incompatible:
        raise HTTPException(409, "Scheduled teaching requires the current space type and capacity")


def check_booked_space_capacity(session, offering_id, capacity):
    minimum = session.scalar(
        select(Room.room_capacity)
        .join(TeachingSession, TeachingSession.room_id == Room.id)
        .where(
            TeachingSession.offering_id == offering_id,
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.session_date >= utcnow().date(),
            Room.room_capacity < capacity,
        )
        .order_by(Room.room_capacity)
        .limit(1)
    )
    if minimum is not None:
        raise HTTPException(409, f"A booked teaching space has {minimum} seats. Choose a larger space first")

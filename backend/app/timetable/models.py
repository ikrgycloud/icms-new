from datetime import date, datetime, time

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class TeachingSession(Base):
    __tablename__ = "teaching_sessions"
    __table_args__ = (
        CheckConstraint("starts_at < ends_at"),
        CheckConstraint("version > 0"),
        Index("ix_teaching_sessions_room_day", "room_id", "session_date"),
        Index("ix_teaching_sessions_offering_day", "offering_id", "session_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"))
    room_id: Mapped[str] = mapped_column(ForeignKey("campus_rooms.id"))
    session_date: Mapped[date] = mapped_column(Date)
    starts_at: Mapped[time] = mapped_column(Time)
    ends_at: Mapped[time] = mapped_column(Time)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1, server_default="1")


class Attendance(Base):
    __tablename__ = "attendance_marks"
    __table_args__ = (CheckConstraint("mark IN ('present', 'late', 'absent', 'excused')"),)

    session_id: Mapped[str] = mapped_column(ForeignKey("teaching_sessions.id"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_records.id"), primary_key=True)
    mark: Mapped[str] = mapped_column(String(12))

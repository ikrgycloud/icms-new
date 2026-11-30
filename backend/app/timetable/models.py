from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Time,
    UniqueConstraint,
)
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
    session_kind: Mapped[str] = mapped_column(
        String(12), CheckConstraint("session_kind IN ('lecture', 'laboratory')"), server_default="lecture"
    )


class Attendance(Base):
    __tablename__ = "attendance_marks"
    __table_args__ = (CheckConstraint("mark IN ('present', 'late', 'absent', 'excused')"),)

    session_id: Mapped[str] = mapped_column(ForeignKey("teaching_sessions.id"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_records.id"), primary_key=True)
    mark: Mapped[str] = mapped_column(String(12))


class AttendanceCorrection(Base):
    __tablename__ = "attendance_corrections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["approval_id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        ForeignKeyConstraint(
            ["session_id", "student_id"],
            ["attendance_marks.session_id", "attendance_marks.student_id"],
        ),
        UniqueConstraint("session_id", "ordinal"),
        CheckConstraint("ordinal > 0"),
        CheckConstraint("previous_mark IN ('present', 'late', 'absent', 'excused')"),
        CheckConstraint("requested_mark IN ('present', 'late', 'absent', 'excused')"),
        CheckConstraint("previous_mark <> requested_mark"),
        Index("ix_attendance_correction_student", "session_id", "student_id", "ordinal"),
    )

    approval_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    session_id: Mapped[str] = mapped_column(String(36))
    student_id: Mapped[str] = mapped_column(String(36))
    ordinal: Mapped[int] = mapped_column()
    previous_mark: Mapped[str] = mapped_column(String(12))
    requested_mark: Mapped[str] = mapped_column(String(12))
    reason: Mapped[str] = mapped_column(String(600))


class AttendancePolicy(Base):
    __tablename__ = "attendance_policies"
    __table_args__ = (
        CheckConstraint("version > 0"),
        CheckConstraint("minimum_percent BETWEEN 0 AND 100"),
    )

    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"), primary_key=True)
    version: Mapped[int] = mapped_column()
    minimum_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    late_as_present: Mapped[bool] = mapped_column(Boolean)
    excused_in_total: Mapped[bool] = mapped_column(Boolean)

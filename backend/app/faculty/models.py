from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base, utcnow


class FacultyMember(Base):
    __tablename__ = "teaching_faculty"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        UniqueConstraint("institution_id", "staff_number"),
        CheckConstraint("version > 0"),
        Index("ix_teaching_faculty_department", "department_id", "name", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id"))
    staff_number: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(180))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class FacultyAllocation(Base):
    __tablename__ = "faculty_allocations"
    __table_args__ = (
        CheckConstraint("role IN ('lead', 'assistant')"),
        CheckConstraint("starts_on <= ends_on"),
        CheckConstraint("version > 0"),
        CheckConstraint("cancelled_at IS NULL OR cancelled_at >= created_at"),
        Index("ix_faculty_allocations_offering_dates", "offering_id", "starts_on", "ends_on"),
        Index("ix_faculty_allocations_instructor_dates", "faculty_id", "starts_on", "ends_on"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"))
    faculty_id: Mapped[str] = mapped_column(ForeignKey("teaching_faculty.id"))
    role: Mapped[str] = mapped_column(String(12))
    starts_on: Mapped[date] = mapped_column()
    ends_on: Mapped[date] = mapped_column()
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

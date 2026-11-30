from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base, utcnow


class Curriculum(Base):
    __tablename__ = "curricula"
    __table_args__ = (
        UniqueConstraint("regulation_id", "version"),
        CheckConstraint("version > 0"),
        CheckConstraint("course_count BETWEEN 1 AND 200"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    regulation_id: Mapped[str] = mapped_column(ForeignKey("academic_regulations.id"))
    title: Mapped[str] = mapped_column(String(160))
    version: Mapped[int] = mapped_column()
    course_count: Mapped[int] = mapped_column()
    prerequisite_count: Mapped[int] = mapped_column(
        CheckConstraint("prerequisite_count BETWEEN 0 AND 19900"), server_default="0"
    )
    basket_count: Mapped[int] = mapped_column(CheckConstraint("basket_count BETWEEN 0 AND 100"), server_default="0")
    equivalency_count: Mapped[int] = mapped_column(
        CheckConstraint("equivalency_count BETWEEN 0 AND 200"), server_default="0"
    )
    published_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CurriculumCourse(Base):
    __tablename__ = "curriculum_courses"
    __table_args__ = (CheckConstraint("credits >= 0"),)

    curriculum_id: Mapped[str] = mapped_column(ForeignKey("curricula.id"), primary_key=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    credits: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    required: Mapped[bool] = mapped_column(Boolean, server_default=true())


class Offering(Base):
    __tablename__ = "course_offerings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["curriculum_id", "course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        UniqueConstraint("section_id", "course_id"),
        CheckConstraint("capacity BETWEEN 1 AND 5000"),
        CheckConstraint("version > 0"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"))
    curriculum_id: Mapped[str] = mapped_column(String(36))
    course_id: Mapped[str] = mapped_column(String(36))
    capacity: Mapped[int] = mapped_column()
    registration_open: Mapped[bool] = mapped_column(Boolean, server_default=true())
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Registration(Base):
    __tablename__ = "course_registrations"
    __table_args__ = (
        CheckConstraint("withdrawn_at IS NULL OR withdrawn_at >= registered_at"),
        Index("ix_course_registrations_roster", "offering_id", "withdrawn_at"),
        Index("ix_course_registrations_student", "student_id", "offering_id"),
    )

    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_records.id"), primary_key=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

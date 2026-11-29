from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class GraduationPolicy(Base):
    __tablename__ = "graduation_policies"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        CheckConstraint("minimum_credits > 0"),
        CheckConstraint("version > 0"),
    )

    regulation_id: Mapped[str] = mapped_column(ForeignKey("academic_regulations.id"), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    curriculum_id: Mapped[str] = mapped_column(ForeignKey("curricula.id"))
    credential: Mapped[str] = mapped_column(String(160))
    minimum_credits: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    version: Mapped[int] = mapped_column()


class Graduation(Base):
    __tablename__ = "student_graduations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        CheckConstraint("policy_version > 0"),
        CheckConstraint("minimum_credits > 0 AND earned_credits >= minimum_credits"),
        Index("ix_graduation_student", "student_id", "id"),
        Index("uq_graduation_scope", "id", "student_id", "group_id", "institution_id", unique=True),
        Index(
            "uq_student_graduation_award",
            "student_id",
            unique=True,
            postgresql_where=text("awarded_at IS NOT NULL"),
            sqlite_where=text("awarded_at IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    source_section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"))
    curriculum_id: Mapped[str] = mapped_column(ForeignKey("curricula.id"))
    credential: Mapped[str] = mapped_column(String(160))
    minimum_credits: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    policy_version: Mapped[int] = mapped_column()
    earned_credits: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    courses: Mapped[list[dict]] = mapped_column(JSON)
    award_date: Mapped[date] = mapped_column(Date)
    awarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

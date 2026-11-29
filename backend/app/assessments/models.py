from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class Assessment(Base):
    __tablename__ = "internal_assessments"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        UniqueConstraint("offering_id", "title"),
        UniqueConstraint("id", "offering_id"),
        UniqueConstraint("id", "group_id", "institution_id"),
        CheckConstraint("max_points > 0"),
        CheckConstraint("version > 0"),
        CheckConstraint("status IN ('draft', 'in_review', 'approved', 'published')"),
        CheckConstraint("(status = 'published') = (published_at IS NOT NULL)"),
        Index("ix_assessments_offering_date", "offering_id", "assessment_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(160))
    assessment_date: Mapped[date] = mapped_column(Date)
    max_points: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    grade_bands: Mapped[list[dict]] = mapped_column(JSON)
    roster_frozen: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[str] = mapped_column(String(16), default="draft", server_default="draft")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AssessmentMark(Base):
    __tablename__ = "assessment_marks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assessment_id", "offering_id"], ["internal_assessments.id", "internal_assessments.offering_id"]
        ),
        ForeignKeyConstraint(
            ["offering_id", "student_id"],
            ["course_registrations.offering_id", "course_registrations.student_id"],
        ),
        CheckConstraint(
            "(status = 'scored' AND points IS NOT NULL AND points >= 0) OR "
            "(status IN ('unmarked', 'absent') AND points IS NULL)"
        ),
    )

    assessment_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    offering_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(10))
    points: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))


class AssessmentMarker(Base):
    __tablename__ = "assessment_markers"

    assessment_id: Mapped[str] = mapped_column(ForeignKey("internal_assessments.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)


class AssessmentReview(Base):
    __tablename__ = "assessment_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["approval_id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        ForeignKeyConstraint(
            ["assessment_id", "group_id", "institution_id"],
            [
                "internal_assessments.id",
                "internal_assessments.group_id",
                "internal_assessments.institution_id",
            ],
        ),
        UniqueConstraint("assessment_id", "submitted_version"),
        CheckConstraint("submitted_version > 0"),
    )

    approval_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    assessment_id: Mapped[str] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    submitted_version: Mapped[int] = mapped_column()

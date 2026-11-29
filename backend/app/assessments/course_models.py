from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class CourseResultBatch(Base):
    __tablename__ = "course_result_batches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        UniqueConstraint("id", "offering_id"),
        UniqueConstraint("offering_id", "revision"),
        CheckConstraint("revision > 0"),
        CheckConstraint("student_count > 0"),
        Index(
            "ix_course_result_published",
            "offering_id",
            unique=True,
            sqlite_where=text("published_at IS NOT NULL"),
            postgresql_where=text("published_at IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    offering_id: Mapped[str] = mapped_column(ForeignKey("course_offerings.id"))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    revision: Mapped[int] = mapped_column()
    student_count: Mapped[int] = mapped_column()
    policy: Mapped[dict] = mapped_column(JSON)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CourseResult(Base):
    __tablename__ = "course_results"
    __table_args__ = (
        ForeignKeyConstraint(
            ["batch_id", "offering_id"], ["course_result_batches.id", "course_result_batches.offering_id"]
        ),
        ForeignKeyConstraint(
            ["offering_id", "student_id"],
            ["course_registrations.offering_id", "course_registrations.student_id"],
        ),
        CheckConstraint("outcome IN ('passed', 'failed', 'incomplete')"),
        CheckConstraint("(outcome = 'incomplete') = (percentage IS NULL)"),
        CheckConstraint("percentage BETWEEN 0 AND 100"),
        CheckConstraint("credits >= 0 AND (outcome = 'passed' OR credits = 0)"),
        CheckConstraint("roster_position > 0"),
        UniqueConstraint("batch_id", "roster_position"),
        Index("ix_course_results_student", "student_id", "batch_id"),
    )

    batch_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    offering_id: Mapped[str] = mapped_column(String(36))
    roster_position: Mapped[int] = mapped_column()
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    outcome: Mapped[str] = mapped_column(String(12))
    credits: Mapped[Decimal] = mapped_column(Numeric(6, 2))

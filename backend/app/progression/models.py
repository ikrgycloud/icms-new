from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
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


class ProgressionPolicy(Base):
    __tablename__ = "progression_policies"
    __table_args__ = (
        CheckConstraint("version > 0"),
        CheckConstraint("minimum_credits >= 0"),
        CheckConstraint("maximum_backlogs >= 0"),
        CheckConstraint("credit_window IN ('term', 'cumulative')"),
        CheckConstraint("minimum_result_percent BETWEEN 0 AND 100"),
    )

    regulation_id: Mapped[str] = mapped_column(ForeignKey("academic_regulations.id"), primary_key=True)
    version: Mapped[int] = mapped_column()
    minimum_credits: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    credit_window: Mapped[str] = mapped_column(String(12))
    maximum_backlogs: Mapped[int] = mapped_column()
    minimum_result_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    require_attendance: Mapped[bool] = mapped_column(Boolean)
    allow_exceptions: Mapped[bool] = mapped_column(Boolean)


class Rollover(Base):
    __tablename__ = "academic_rollovers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        UniqueConstraint("id", "group_id", "institution_id"),
        CheckConstraint("source_section_id <> target_section_id"),
        CheckConstraint("student_count > 0"),
        Index("ix_rollover_source", "source_section_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    source_section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"))
    target_section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"))
    policy: Mapped[dict] = mapped_column(JSON)
    student_count: Mapped[int] = mapped_column()
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RolloverMember(Base):
    __tablename__ = "academic_rollover_members"
    __table_args__ = (
        CheckConstraint("position > 0"),
        CheckConstraint("outcome IN ('eligible', 'held', 'exception')"),
        CheckConstraint("credits >= 0"),
        UniqueConstraint("rollover_id", "position"),
        Index("ix_rollover_student", "student_id", "rollover_id"),
    )

    rollover_id: Mapped[str] = mapped_column(ForeignKey("academic_rollovers.id"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_records.id"), primary_key=True)
    position: Mapped[int] = mapped_column()
    outcome: Mapped[str] = mapped_column(String(12))
    credits: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    backlogs: Mapped[list[str]] = mapped_column(JSON)
    reasons: Mapped[list[str]] = mapped_column(JSON)
    exception_reason: Mapped[str | None] = mapped_column(String(600))


class RolloverReversal(Base):
    __tablename__ = "academic_rollover_reversals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["rollover_id", "group_id", "institution_id"],
            ["academic_rollovers.id", "academic_rollovers.group_id", "academic_rollovers.institution_id"],
        ),
        ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        Index("ix_rollover_reversal_attempts", "rollover_id"),
        Index(
            "ix_rollover_applied_reversal",
            "rollover_id",
            unique=True,
            sqlite_where=text("applied_at IS NOT NULL"),
            postgresql_where=text("applied_at IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    rollover_id: Mapped[str] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    reason: Mapped[str] = mapped_column(String(600))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CurrentPlacement(Base):
    __tablename__ = "student_current_placements"
    __table_args__ = (
        CheckConstraint("(rollover_id IS NULL) <> (section_change_id IS NULL)", name="ck_current_placement_source"),
    )

    student_id: Mapped[str] = mapped_column(ForeignKey("student_records.id"), primary_key=True)
    section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"), index=True)
    rollover_id: Mapped[str | None] = mapped_column(ForeignKey("academic_rollovers.id"))
    section_change_id: Mapped[str | None] = mapped_column(
        ForeignKey("student_section_changes.id", name="fk_current_section_change")
    )

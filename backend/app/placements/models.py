from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class SectionChange(Base):
    __tablename__ = "student_section_changes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        CheckConstraint("source_section_id IS NULL OR source_section_id <> target_section_id"),
        CheckConstraint("source_section_id IS NOT NULL OR source_movement_id IS NULL"),
        CheckConstraint("applied_at IS NULL OR closed_at IS NULL"),
        CheckConstraint("(closed_at IS NULL) = (closure_reason IS NULL)"),
        Index("ix_student_section_changes", "student_id", "applied_at", "id"),
        Index(
            "uq_applied_readmission_placement",
            "readmission_id",
            unique=True,
            postgresql_where=text("applied_at IS NOT NULL AND readmission_id IS NOT NULL"),
            sqlite_where=text("applied_at IS NOT NULL AND readmission_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    student_id: Mapped[str] = mapped_column(String(36))
    source_section_id: Mapped[str | None] = mapped_column(ForeignKey("academic_sections.id"))
    source_movement_id: Mapped[str | None] = mapped_column(String(36))
    target_section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"))
    readmission_id: Mapped[str | None] = mapped_column(ForeignKey("student_standing_changes.id"))
    reason: Mapped[str] = mapped_column(String(600))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closure_reason: Mapped[str | None] = mapped_column(String(600))

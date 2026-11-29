from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class StandingChange(Base):
    __tablename__ = "student_standing_changes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        UniqueConstraint("student_id", "applied_version"),
        CheckConstraint("previous_version >= 0"),
        CheckConstraint("(applied_at IS NULL) = (applied_version IS NULL)"),
        CheckConstraint("applied_version IS NULL OR applied_version = previous_version + 1"),
        CheckConstraint(
            "previous_status IN ('active', 'detained', 'suspended', 'absconded', 'discontinued', 'expired')"
        ),
        CheckConstraint(
            "target_status IN ('active', 'detained', 'suspended', 'absconded', 'discontinued', 'expired')"
        ),
        CheckConstraint("previous_status <> target_status"),
        CheckConstraint(
            "action IN ('detain', 'suspend', 'reinstate', 'record_absconded', 'discontinue', 'expire', 'readmit')"
        ),
        Index("ix_standing_history", "student_id", "group_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("student_records.id"))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    action: Mapped[str] = mapped_column(String(24))
    reason: Mapped[str] = mapped_column(String(600))
    previous_status: Mapped[str] = mapped_column(String(16))
    target_status: Mapped[str] = mapped_column(String(16))
    previous_version: Mapped[int] = mapped_column()
    applied_version: Mapped[int | None] = mapped_column()
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

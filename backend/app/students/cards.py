from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKeyConstraint, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class StudentIdCard(Base):
    __tablename__ = "student_id_cards"
    __table_args__ = (
        ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        CheckConstraint("issued_on <= valid_until"),
        CheckConstraint("(revoked_at IS NULL) = (revocation_reason IS NULL)"),
        CheckConstraint("revoked_at IS NULL OR revoked_at >= created_at"),
        Index("ix_student_card_history", "student_id", "created_at", "number"),
        Index(
            "uq_open_student_card",
            "student_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
    )

    number: Mapped[str] = mapped_column(String(16), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    student_name: Mapped[str] = mapped_column(String(160))
    registration_number: Mapped[str] = mapped_column(String(40))
    institution_name: Mapped[str] = mapped_column(String(160))
    issued_on: Mapped[date] = mapped_column(Date)
    valid_until: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String(300))

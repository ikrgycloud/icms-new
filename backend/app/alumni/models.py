from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, String, false
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class AlumniRecord(Base):
    __tablename__ = "alumni_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["graduation_id", "student_id", "group_id", "institution_id"],
            [
                "student_graduations.id",
                "student_graduations.student_id",
                "student_graduations.group_id",
                "student_graduations.institution_id",
            ],
        ),
        CheckConstraint("version >= 1"),
        Index("ix_alumni_scope", "group_id", "institution_id", "archived", "student_id"),
    )

    student_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    graduation_id: Mapped[str] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    contact_email: Mapped[str | None] = mapped_column(String(200))
    employer: Mapped[str | None] = mapped_column(String(160))
    position: Mapped[str | None] = mapped_column(String(120))
    employment_city: Mapped[str | None] = mapped_column(String(120))
    archived: Mapped[bool] = mapped_column(server_default=false())
    version: Mapped[int] = mapped_column()
    converted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

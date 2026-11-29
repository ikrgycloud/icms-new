from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_records.id", "student_records.group_id", "student_records.institution_id"],
        ),
        UniqueConstraint("student_id", "group_id", "institution_id"),
        CheckConstraint("version >= 1"),
    )

    student_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    preferred_name: Mapped[str | None] = mapped_column(String(160))
    birth_date: Mapped[date | None] = mapped_column(Date)
    email: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    address: Mapped[str | None] = mapped_column(String(400))
    version: Mapped[int] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class StudentContact(Base):
    __tablename__ = "student_profile_contacts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["student_id", "group_id", "institution_id"],
            ["student_profiles.student_id", "student_profiles.group_id", "student_profiles.institution_id"],
        ),
        CheckConstraint("kind IN ('guardian', 'emergency')"),
        CheckConstraint("phone IS NOT NULL OR (kind = 'guardian' AND email IS NOT NULL)"),
        Index("ix_student_contacts", "student_id", "kind", "name", "id"),
        Index(
            "uq_student_contact_primary",
            "student_id",
            "kind",
            unique=True,
            postgresql_where=text("is_primary"),
            sqlite_where=text("is_primary"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_id: Mapped[str] = mapped_column(String(36))
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(160))
    relationship: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(400))
    is_primary: Mapped[bool] = mapped_column()

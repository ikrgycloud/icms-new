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

from backend.app.core.database import Base, utcnow


class Application(Base):
    __tablename__ = "admission_applications"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        ForeignKeyConstraint(
            ["approval_id", "group_id", "institution_id"],
            ["approval_requests.id", "approval_requests.group_id", "approval_requests.institution_id"],
        ),
        ForeignKeyConstraint(["created_by", "group_id"], ["users.id", "users.group_id"]),
        UniqueConstraint("id", "group_id", "institution_id"),
        UniqueConstraint("approval_id", "group_id"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'rejected', 'offered', 'accepted', 'enrolled', 'withdrawn')"
        ),
        Index("ix_admissions_pipeline", "group_id", "institution_id", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    applicant_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(200))
    intake: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    approval_id: Mapped[str | None] = mapped_column(String(36))
    created_by: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Student(Base):
    __tablename__ = "student_records"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        ForeignKeyConstraint(
            ["application_id", "group_id", "institution_id"],
            [
                "admission_applications.id",
                "admission_applications.group_id",
                "admission_applications.institution_id",
            ],
        ),
        UniqueConstraint("application_id"),
        UniqueConstraint("group_id", "registration_number"),
        Index("uq_students_scope", "id", "group_id", "institution_id", unique=True),
        Index("ix_students_institution", "group_id", "institution_id", "registration_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    application_id: Mapped[str] = mapped_column(String(36))
    initial_section_id: Mapped[str | None] = mapped_column(
        ForeignKey("academic_sections.id", name="fk_student_initial_section"), index=True
    )
    registration_number: Mapped[str] = mapped_column(String(40))
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

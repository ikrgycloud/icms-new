from datetime import datetime

from sqlalchemy import (
    JSON,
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


class Template(Base):
    __tablename__ = "approval_templates"
    __table_args__ = (
        UniqueConstraint("id", "group_id"),
        UniqueConstraint("group_id", "key", "version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("education_groups.id"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    version: Mapped[int] = mapped_column()
    name: Mapped[str] = mapped_column(String(160))
    stages: Mapped[list[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Approval(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        UniqueConstraint("id", "group_id"),
        UniqueConstraint("id", "group_id", "institution_id"),
        ForeignKeyConstraint(
            ["template_id", "group_id"], ["approval_templates.id", "approval_templates.group_id"]
        ),
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        ForeignKeyConstraint(["submitted_by", "group_id"], ["users.id", "users.group_id"]),
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'returned', 'cancelled')"),
        Index("ix_approval_inbox", "group_id", "institution_id", "status", "submitted_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("education_groups.id"))
    institution_id: Mapped[str] = mapped_column(String(36))
    template_id: Mapped[str] = mapped_column(String(36))
    submitted_by: Mapped[str] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    stage: Mapped[int] = mapped_column(default=0, server_default="0")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Decision(Base):
    __tablename__ = "approval_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["request_id", "group_id"], ["approval_requests.id", "approval_requests.group_id"]
        ),
        ForeignKeyConstraint(["actor_id", "group_id"], ["users.id", "users.group_id"]),
        UniqueConstraint("request_id", "group_id", "stage"),
        CheckConstraint("action IN ('approve', 'reject', 'return', 'cancel')"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    request_id: Mapped[str] = mapped_column(String(36))
    stage: Mapped[int] = mapped_column()
    actor_id: Mapped[str] = mapped_column(String(36))
    role: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(600))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

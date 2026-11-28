from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base, utcnow


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("id", "group_id", name="uq_users_tenant"),
        UniqueConstraint("oidc_subject", name="uq_users_oidc_subject"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(500))
    group_id: Mapped[str | None] = mapped_column(ForeignKey("education_groups.id"), index=True)
    role: Mapped[str] = mapped_column(String(30))
    active: Mapped[bool] = mapped_column(Boolean(), default=True, server_default=true())
    oidc_subject: Mapped[str | None] = mapped_column(String(255))


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class LoginBudget(Base):
    __tablename__ = "login_budgets"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window: Mapped[int] = mapped_column()
    attempts: Mapped[int] = mapped_column()


class Role(Base):
    __tablename__ = "access_roles"
    __table_args__ = (UniqueConstraint("id", "group_id"), UniqueConstraint("group_id", "name"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("education_groups.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    permissions: Mapped[list[str]] = mapped_column(JSON)


class Grant(Base):
    __tablename__ = "access_grants"
    __table_args__ = (
        ForeignKeyConstraint(["role_id", "group_id"], ["access_roles.id", "access_roles.group_id"]),
        ForeignKeyConstraint(["user_id", "group_id"], ["users.id", "users.group_id"]),
        CheckConstraint("scope_kind IN ('group', 'institution', 'campus', 'department')"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("education_groups.id"), index=True)
    role_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    scope_kind: Mapped[str] = mapped_column(String(20))
    scope_id: Mapped[str] = mapped_column(String(36))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

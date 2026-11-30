from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base, utcnow


class CalendarRevision(Base):
    __tablename__ = "academic_calendar_revisions"
    __table_args__ = (
        UniqueConstraint("year_id", "version"),
        CheckConstraint("version > 0"),
        CheckConstraint("starts_on <= ends_on"),
        CheckConstraint("entry_count BETWEEN 0 AND 200"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    year_id: Mapped[str] = mapped_column(ForeignKey("academic_years.id"))
    version: Mapped[int] = mapped_column()
    starts_on: Mapped[date] = mapped_column()
    ends_on: Mapped[date] = mapped_column()
    entry_count: Mapped[int] = mapped_column()
    published_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CalendarEntry(Base):
    __tablename__ = "academic_calendar_entries"
    __table_args__ = (
        CheckConstraint("position BETWEEN 1 AND 200"),
        CheckConstraint("starts_on <= ends_on"),
        CheckConstraint("kind IN ('event', 'holiday', 'milestone', 'registration', 'examination')"),
        UniqueConstraint("revision_id", "kind", "title", "starts_on", "ends_on"),
        Index("ix_academic_calendar_entries_start", "revision_id", "kind", "starts_on"),
    )

    revision_id: Mapped[str] = mapped_column(ForeignKey("academic_calendar_revisions.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(160))
    starts_on: Mapped[date] = mapped_column()
    ends_on: Mapped[date] = mapped_column()
    notes: Mapped[str | None] = mapped_column(String(600))

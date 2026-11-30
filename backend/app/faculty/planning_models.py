from datetime import date, datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.core.database import Base, utcnow


class FacultyPlanningPolicy(Base):
    __tablename__ = "faculty_planning_policies"
    __table_args__ = (
        UniqueConstraint("faculty_id", "version"),
        CheckConstraint("version > 0"),
        CheckConstraint("weekly_minutes_limit IS NULL OR weekly_minutes_limit BETWEEN 1 AND 10080"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    faculty_id: Mapped[str] = mapped_column(ForeignKey("teaching_faculty.id"))
    version: Mapped[int] = mapped_column()
    effective_on: Mapped[date] = mapped_column()
    weekly_minutes_limit: Mapped[int | None] = mapped_column()
    weekly_windows: Mapped[list[dict]] = mapped_column(JSON)
    unavailable_dates: Mapped[list[dict]] = mapped_column(JSON)
    published_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

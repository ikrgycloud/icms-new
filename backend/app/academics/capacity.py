from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, String, func, select
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.academics.models import Section
from backend.app.admissions.models import Student
from backend.app.core.database import Base
from backend.app.progression.placement import effective_section_id


class SectionCapacity(Base):
    __tablename__ = "section_capacities"
    __table_args__ = (
        ForeignKeyConstraint(["institution_id", "group_id"], ["institutions.id", "institutions.group_id"]),
        CheckConstraint("capacity IS NULL OR capacity > 0"),
        CheckConstraint("version >= 1"),
    )

    section_id: Mapped[str] = mapped_column(ForeignKey("academic_sections.id"), primary_key=True)
    group_id: Mapped[str] = mapped_column(String(36))
    institution_id: Mapped[str] = mapped_column(String(36))
    capacity: Mapped[int | None] = mapped_column()
    version: Mapped[int] = mapped_column()


class SeatAvailability(BaseModel):
    capacity: int | None
    allocated: int
    available: int | None
    version: int


def allocated_students(section_id, group_id):
    return select(func.count(Student.id)).where(
        Student.group_id == group_id, effective_section_id() == section_id
    )


def seat_status(session, section_id, group_id):
    count = allocated_students(section_id, group_id).scalar_subquery()
    capacity, version, allocated = session.execute(
        select(SectionCapacity.capacity, SectionCapacity.version, count)
        .select_from(Section)
        .outerjoin(
            SectionCapacity,
            (SectionCapacity.section_id == Section.id) & (SectionCapacity.group_id == group_id),
        )
        .where(Section.id == section_id)
    ).one()
    return SeatAvailability(
        capacity=capacity,
        allocated=allocated,
        available=capacity - allocated if capacity is not None else None,
        version=version or 0,
    )


def ensure_seats(session, section_id, group_id, requested=1):
    limit = session.get(SectionCapacity, section_id)
    if limit is not None and limit.capacity is not None:
        occupied = session.scalar(allocated_students(section_id, group_id))
        if occupied + requested > limit.capacity:
            raise HTTPException(409, "Section capacity is insufficient for the selected students")

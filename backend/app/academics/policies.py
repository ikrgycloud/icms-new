from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from backend.app.academics.calendar_models import CalendarEntry, CalendarRevision
from backend.app.academics.models import AcademicYear, Semester


def lock_year(session: Session, year_id: str) -> AcademicYear:
    # Date edits and term writers take the same row gate before reading the boundaries.
    # On SQLite even a no-op UPDATE acquires the write reservation.
    session.execute(
        update(AcademicYear)
        .where(AcademicYear.id == year_id)
        .values(version=AcademicYear.version)
        .execution_options(synchronize_session=False)
    )
    return session.get(AcademicYear, year_id, populate_existing=True)


def validate_window(
    session: Session,
    changes: dict,
    current: AcademicYear | Semester | None,
    parent_year: AcademicYear | None,
) -> None:
    if parent_year:
        year = lock_year(session, parent_year.id)
        if not year.active:
            raise HTTPException(409, "This academic year is suspended")
    elif current:
        current = lock_year(session, current.id)

    starts = changes.get("starts_on", current.starts_on if current else None)
    ends = changes.get("ends_on", current.ends_on if current else None)
    if not isinstance(starts, date) or not isinstance(ends, date) or starts > ends:
        raise HTTPException(422, "Provide a valid start and end date")

    if parent_year and (starts < year.starts_on or ends > year.ends_on):
        raise HTTPException(422, "Semester dates must fall within the academic year")
    if isinstance(current, AcademicYear) and {"starts_on", "ends_on"} & changes.keys():
        outside = session.scalar(
            select(Semester.id)
            .where(
                Semester.academic_year_id == current.id,
                or_(Semester.starts_on < starts, Semester.ends_on > ends),
            )
            .limit(1)
        )
        if outside:
            raise HTTPException(409, "These dates would exclude an existing semester")
        latest = (
            select(func.max(CalendarRevision.version))
            .where(CalendarRevision.year_id == current.id)
            .correlate(None)
            .scalar_subquery()
        )
        calendar_outside = session.scalar(
            select(CalendarEntry.revision_id)
            .join(CalendarRevision)
            .where(
                CalendarRevision.year_id == current.id,
                CalendarRevision.version == latest,
                or_(CalendarEntry.starts_on < starts, CalendarEntry.ends_on > ends),
            )
            .limit(1)
        )
        if calendar_outside:
            raise HTTPException(409, "These dates would exclude entries in the current academic calendar")

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from backend.app.academics.calendar_models import CalendarEntry, CalendarRevision
from backend.app.academics.models import AcademicYear, Section, Semester
from backend.app.academics.policies import lock_year
from backend.app.core.database import Database, commit, iso_utc, uid, utcnow
from backend.app.directory.catalog import Kind, require_active
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor
from backend.app.teaching.models import Offering
from backend.app.teaching.schemas import Input, RecordId
from backend.app.teaching.scope import academic_choices, authorized_path, institution_id, path_member
from backend.app.timetable.models import TeachingSession

router = APIRouter(prefix="/groups/{group_id}/academic-calendars", tags=["Academic calendars"])
CalendarKind = Literal["event", "holiday", "milestone", "registration", "examination"]
Search = Annotated[str, Query(max_length=160)]
Version = Annotated[int | None, Query(ge=1, le=2_147_483_647)]


class Entry(Input):
    model_config = ConfigDict(from_attributes=True)

    kind: CalendarKind
    title: str = Field(min_length=1, max_length=160)
    starts_on: date
    ends_on: date
    notes: str | None = Field(default=None, max_length=600)


class CalendarInput(Input):
    expected_version: int = Field(ge=0, lt=2_147_483_647)
    entries: list[Entry] = Field(max_length=200)


class PublishedCalendar(BaseModel):
    version: int
    starts_on: date
    ends_on: date
    published_at: str
    entries: list[Entry]


class YearCalendar(BaseModel):
    year_id: str
    year_name: str
    year_starts_on: date
    year_ends_on: date
    active: bool
    latest_version: int
    publication: PublishedCalendar | None


def current_revision(year_id):
    return select(func.max(CalendarRevision.version)).where(CalendarRevision.year_id == year_id).correlate(None)


def holiday_on(session, year_id, day):
    return session.scalar(
        select(CalendarEntry.title)
        .join(CalendarRevision)
        .where(
            CalendarRevision.year_id == year_id,
            CalendarRevision.version == current_revision(year_id).scalar_subquery(),
            CalendarEntry.kind == "holiday",
            CalendarEntry.starts_on <= day,
            CalendarEntry.ends_on >= day,
        )
        .order_by(CalendarEntry.position)
        .limit(1)
    )


def year_calendar(session, year, active, version, *, semester=None):
    latest = session.scalar(current_revision(year.id)) or 0
    chosen = version or latest
    publication = None
    if chosen:
        revision = session.scalar(
            select(CalendarRevision).where(
                CalendarRevision.year_id == year.id,
                CalendarRevision.version == chosen,
            )
        )
        if revision is None:
            raise HTTPException(404, "Calendar revision not found")
        query = select(CalendarEntry).where(CalendarEntry.revision_id == revision.id)
        if semester:
            query = query.where(
                CalendarEntry.starts_on <= semester.ends_on, CalendarEntry.ends_on >= semester.starts_on
            )
        entries = session.scalars(
            query.order_by(CalendarEntry.starts_on, CalendarEntry.ends_on, CalendarEntry.position)
        ).all()
        publication = PublishedCalendar(
            version=revision.version,
            starts_on=revision.starts_on,
            ends_on=revision.ends_on,
            published_at=iso_utc(revision.published_at),
            entries=entries,
        )
    return YearCalendar(
        year_id=year.id,
        year_name=year.name,
        year_starts_on=year.starts_on,
        year_ends_on=year.ends_on,
        active=active,
        latest_version=latest,
        publication=publication,
    )


def validate_entries(session, year, entries):
    if any(not year.starts_on <= entry.starts_on <= entry.ends_on <= year.ends_on for entry in entries):
        raise HTTPException(422, "Use entry dates within the academic year in chronological order")
    identities = {(item.kind, item.title.casefold(), item.starts_on, item.ends_on) for item in entries}
    if len(identities) != len(entries):
        raise HTTPException(422, "List each calendar entry only once")
    holidays = [item for item in entries if item.kind == "holiday"]
    if not holidays:
        return
    day = session.scalar(
        select(TeachingSession.session_date)
        .join(Offering)
        .join(Section, Section.id == Offering.section_id)
        .join(Semester, Semester.id == Section.semester_id)
        .where(
            Semester.academic_year_id == year.id,
            TeachingSession.cancelled_at.is_(None),
            or_(*(TeachingSession.session_date.between(item.starts_on, item.ends_on) for item in holidays)),
        )
        .order_by(TeachingSession.session_date)
        .limit(1)
    )
    if day:
        title = next(item.title for item in holidays if item.starts_on <= day <= item.ends_on)
        raise HTTPException(
            409,
            f"{title} overlaps teaching on {day.isoformat()}. Reschedule or cancel those sessions before publishing",
        )


@router.get("/years")
def years(group_id: str, actor: CurrentActor, session: Database, q: Search = ""):
    return academic_choices(session, actor, group_id, Kind.YEAR, q)


@router.get("/years/{year_id}", response_model=YearCalendar)
def by_year(
    group_id: str, year_id: RecordId, actor: CurrentActor, session: Database, version: Version = None
):
    path = authorized_path(session, actor, group_id, Kind.YEAR, year_id, Permission.ACADEMIC_READ)
    return year_calendar(session, path[0], all(node.active for node in path), version)


@router.get("/sections/{section_id}", response_model=YearCalendar)
def by_section(group_id: str, section_id: RecordId, actor: CurrentActor, session: Database):
    path = authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.ACADEMIC_READ)
    return year_calendar(
        session,
        path_member(path, AcademicYear),
        all(node.active for node in path),
        None,
        semester=path_member(path, Semester),
    )


@router.post("/years/{year_id}", response_model=YearCalendar, status_code=201)
def publish(
    body: CalendarInput,
    group_id: str,
    year_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    path = authorized_path(session, actor, group_id, Kind.YEAR, year_id, Permission.ACADEMIC_PLAN)
    year = lock_year(session, year_id)
    require_active(path)
    latest = session.scalar(current_revision(year.id)) or 0
    if latest != body.expected_version:
        raise HTTPException(409, "The calendar has changed. Reload the current version before publishing")
    validate_entries(session, year, body.entries)
    revision = CalendarRevision(
        id=uid(),
        year_id=year.id,
        version=latest + 1,
        starts_on=year.starts_on,
        ends_on=year.ends_on,
        entry_count=len(body.entries),
        published_by=actor.user.id,
        published_at=utcnow(),
    )
    session.add(revision)
    session.flush()
    session.add_all(
        CalendarEntry(revision_id=revision.id, position=position, **item.model_dump())
        for position, item in enumerate(body.entries, start=1)
    )
    actor.record(
        session,
        request,
        group_id,
        "academic_calendar.published",
        revision.id,
        institution_id=institution_id(path),
        data={"year_id": year.id, "version": revision.version, "entry_count": revision.entry_count},
    )
    result = year_calendar(session, year, True, None)
    commit(session)
    return result

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import or_, select

from backend.app.academics.models import Semester
from backend.app.academics.policies import lock_year
from backend.app.core.database import Database, commit, uid, utcnow
from backend.app.core.schemas import Page
from backend.app.directory.catalog import Kind, path_query, require_active, scope_filter
from backend.app.directory.models import Department, Institution
from backend.app.faculty.models import FacultyAllocation, FacultyMember
from backend.app.faculty.planning import limits_for_new_sessions
from backend.app.faculty.schemas import (
    AllocationChange,
    AllocationInput,
    AllocationPage,
    AllocationView,
    EndAllocation,
    FacultyChange,
    FacultyCreate,
    FacultyView,
)
from backend.app.faculty.service import (
    allocation_overlap,
    allocation_view,
    available_faculty,
    existing_timetable_conflict,
    faculty_context,
    lock_institution,
)
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import authorized_path, institution_id, path_member
from backend.app.teaching.service import offering_context
from backend.app.timetable.models import TeachingSession

router = APIRouter(prefix="/groups/{group_id}/faculty", tags=["Faculty and subject allocation"])
Search = Annotated[str, Query(max_length=160)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


@router.get("/departments")
def departments(group_id: str, actor: CurrentActor, session: Database, q: Search = ""):
    access = actor.require(group_id, Permission.ACADEMIC_READ)
    matches = scope_filter(
        path_query(Kind.DEPARTMENT, group_id), Kind.DEPARTMENT, access.scope_kind, access.scope_id
    )
    paths = session.execute(
        matches.where(
            or_(Department.name.icontains(q, autoescape=True), Institution.name.icontains(q, autoescape=True))
        )
        .order_by(Department.name, Department.id)
        .limit(100)
    ).all()
    return [
        {
            "id": path[0].id,
            "name": " · ".join(item.name for item in path[:-1]),
            "active": all(item.active for item in path),
        }
        for path in paths
    ]


@router.get("", response_model=Page[FacultyView])
def list_faculty(
    group_id: str,
    department_id: RecordId,
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    offset: Offset = 0,
):
    path = authorized_path(session, actor, group_id, Kind.DEPARTMENT, department_id, Permission.ACADEMIC_READ)
    rows = session.scalars(
        select(FacultyMember)
        .where(
            FacultyMember.group_id == group_id,
            FacultyMember.institution_id == institution_id(path),
            FacultyMember.department_id == department_id,
            or_(
                FacultyMember.name.icontains(q, autoescape=True),
                FacultyMember.staff_number.icontains(q, autoescape=True),
            ),
        )
        .order_by(FacultyMember.name, FacultyMember.id)
        .offset(offset)
        .limit(26)
    ).all()
    return {"items": rows[:25], "has_more": len(rows) > 25}


@router.post("", response_model=FacultyView, status_code=201)
def add_faculty(body: FacultyCreate, group_id: str, actor: CurrentActor, session: Database, request: Request):
    path = authorized_path(
        session, actor, group_id, Kind.DEPARTMENT, body.department_id, Permission.ACADEMIC_PLAN
    )
    institution = lock_institution(session, path)
    require_active(path)
    if session.scalar(
        select(FacultyMember.id).where(
            FacultyMember.institution_id == institution.id, FacultyMember.staff_number == body.staff_number
        )
    ):
        raise HTTPException(409, "This staff number is already registered in the institution")
    row = FacultyMember(id=uid(), institution_id=institution.id, group_id=group_id, **body.model_dump())
    session.add(row)
    actor.record(
        session,
        request,
        group_id,
        "faculty.recorded",
        row.id,
        institution_id=institution.id,
        data={"department_id": row.department_id},
    )
    session.flush()
    result = FacultyView.model_validate(row)
    commit(session)
    return result


@router.patch("/{faculty_id}", response_model=FacultyView)
def update_faculty(
    body: FacultyChange,
    group_id: str,
    faculty_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    row, path = faculty_context(session, actor, group_id, faculty_id, Permission.ACADEMIC_PLAN)
    institution = lock_institution(session, path)
    session.refresh(row)
    if row.version != body.version:
        raise HTTPException(409, "Reload the current faculty record")
    if body.active:
        require_active(path)
    elif row.active and session.scalar(
        select(FacultyAllocation.id)
        .where(
            FacultyAllocation.faculty_id == row.id,
            FacultyAllocation.cancelled_at.is_(None),
            FacultyAllocation.ends_on >= utcnow().date(),
        )
        .limit(1)
    ):
        raise HTTPException(
            409, "End current and future teaching allocations before suspending this faculty member"
        )
    row.name = body.name
    row.active = body.active
    row.version += 1
    actor.record(
        session,
        request,
        group_id,
        "faculty.updated",
        row.id,
        institution_id=institution.id,
        data={"active": row.active, "version": row.version},
    )
    result = FacultyView.model_validate(row)
    commit(session)
    return result


@router.get("/offerings/{offering_id}", response_model=AllocationPage)
def allocations(
    group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    offering, path = offering_context(session, actor, group_id, offering_id, Permission.ACADEMIC_READ)
    semester = path_member(path, Semester)
    rows = session.execute(
        select(FacultyAllocation, FacultyMember)
        .join(FacultyMember)
        .where(FacultyAllocation.offering_id == offering.id)
        .order_by(FacultyAllocation.starts_on.desc(), FacultyAllocation.id)
        .offset(offset)
        .limit(26)
    ).all()
    return AllocationPage(
        term_starts_on=semester.starts_on,
        term_ends_on=semester.ends_on,
        items=[allocation_view(*row) for row in rows[:25]],
        has_more=len(rows) > 25,
    )


@router.get("/offerings/{offering_id}/choices", response_model=list[FacultyView])
def choices(group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, q: Search = ""):
    _, path = offering_context(session, actor, group_id, offering_id, Permission.ACADEMIC_PLAN)
    query = available_faculty(institution_id(path), path, actor.access).where(
        or_(
            FacultyMember.name.icontains(q, autoescape=True),
            FacultyMember.staff_number.icontains(q, autoescape=True),
        ),
    )
    return session.scalars(query.order_by(FacultyMember.name, FacultyMember.id).limit(50)).all()


@router.post("/offerings/{offering_id}", response_model=AllocationView, status_code=201)
def assign(
    body: AllocationInput,
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    offering, path = offering_context(session, actor, group_id, offering_id, Permission.ACADEMIC_PLAN)
    institution = lock_institution(session, path)
    term = path_member(path, Semester)
    lock_year(session, term.academic_year_id)
    session.refresh(term)
    require_active(path)
    if not term.starts_on <= body.starts_on <= body.ends_on <= term.ends_on:
        raise HTTPException(422, "Use allocation dates within the offering's semester")
    faculty = session.scalar(
        available_faculty(institution.id, path, actor.access).where(FacultyMember.id == body.faculty_id)
    )
    if faculty is None:
        raise HTTPException(422, "Choose an active faculty member within the institution and your scope")
    if allocation_overlap(session, offering.id, body):
        raise HTTPException(
            409, "This period overlaps an allocation for the faculty member or the offering's lead"
        )
    conflict = existing_timetable_conflict(session, offering.id, body)
    if conflict:
        raise HTTPException(
            409, f"This allocation overlaps the faculty member's timetable on {conflict.isoformat()}"
        )
    sessions = session.scalars(
        select(TeachingSession).where(
            TeachingSession.offering_id == offering.id,
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.session_date.between(body.starts_on, body.ends_on),
        )
    ).all()
    limits_for_new_sessions(session, faculty, sessions)
    row = FacultyAllocation(id=uid(), offering_id=offering.id, created_by=actor.user.id, **body.model_dump())
    session.add(row)
    actor.record(
        session,
        request,
        group_id,
        "faculty.allocated",
        row.id,
        institution_id=institution.id,
        data={"offering_id": offering.id, "faculty_id": faculty.id, "role": row.role},
    )
    session.flush()
    result = allocation_view(row, faculty)
    commit(session)
    return result


def allocation_context(session, actor, group_id, offering_id, allocation_id):
    offering, path = offering_context(session, actor, group_id, offering_id, Permission.ACADEMIC_PLAN)
    institution = lock_institution(session, path)
    row = session.execute(
        select(FacultyAllocation, FacultyMember)
        .join(FacultyMember)
        .where(
            FacultyAllocation.id == allocation_id,
            FacultyAllocation.offering_id == offering.id,
            FacultyMember.institution_id == institution.id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Faculty allocation not found")
    return institution, *row


def check_teaching_history(session, row, since):
    historical = session.scalar(
        select(TeachingSession.id)
        .where(
            TeachingSession.offering_id == row.offering_id,
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.session_date.between(since, min(row.ends_on, utcnow().date())),
        )
        .limit(1)
    )
    if historical:
        raise HTTPException(
            409, "This change would remove teaching sessions from the faculty allocation history"
        )


@router.post("/offerings/{offering_id}/{allocation_id}/end", response_model=AllocationView)
def end(
    body: EndAllocation,
    group_id: str,
    offering_id: RecordId,
    allocation_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    institution, row, faculty = allocation_context(session, actor, group_id, offering_id, allocation_id)
    if row.cancelled_at or row.version != body.version:
        raise HTTPException(409, "Reload the current faculty allocation")
    if not row.starts_on <= body.ends_on < row.ends_on:
        raise HTTPException(422, "Use an earlier end date within the allocation")
    check_teaching_history(session, row, body.ends_on + timedelta(days=1))
    row.ends_on = body.ends_on
    row.version += 1
    actor.record(
        session,
        request,
        group_id,
        "faculty.allocation_ended",
        row.id,
        institution_id=institution.id,
        data={"ends_on": row.ends_on.isoformat(), "reason": body.reason},
    )
    result = allocation_view(row, faculty)
    commit(session)
    return result


@router.post("/offerings/{offering_id}/{allocation_id}/cancel", response_model=AllocationView)
def cancel(
    body: AllocationChange,
    group_id: str,
    offering_id: RecordId,
    allocation_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    institution, row, faculty = allocation_context(session, actor, group_id, offering_id, allocation_id)
    if row.cancelled_at:
        return allocation_view(row, faculty)
    if row.version != body.version:
        raise HTTPException(409, "Reload the current faculty allocation")
    check_teaching_history(session, row, row.starts_on)
    row.cancelled_at = utcnow()
    row.version += 1
    actor.record(
        session,
        request,
        group_id,
        "faculty.allocation_cancelled",
        row.id,
        institution_id=institution.id,
        data={"reason": body.reason},
    )
    result = allocation_view(row, faculty)
    commit(session)
    return result

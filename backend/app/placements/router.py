from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import or_

from backend.app.academics.capacity import SectionCapacity, allocated_students, ensure_seats
from backend.app.academics.models import AcademicYear, Section, Semester
from backend.app.admissions.service import scoped_student
from backend.app.core.database import Database, commit, insert_on_conflict, lock_versioned, utcnow
from backend.app.directory.catalog import CATALOG, Kind, ancestry, path_query, require_active
from backend.app.directory.models import Institution
from backend.app.governance.models import Approval
from backend.app.governance.service import SECTION_PLACEMENT, record_submission, start_request
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.placements.models import SectionChange
from backend.app.placements.schemas import (
    ChangeInput,
    CloseInput,
    PlacementsView,
    SectionChangeView,
    SectionChoice,
)
from backend.app.placements.service import (
    active_request,
    available_readmission,
    change_view,
    current_position,
    placement_hold,
    requests_for,
    require_readmission,
    section_name,
    section_path,
)
from backend.app.progression.models import CurrentPlacement
from backend.app.progression.schemas import DecisionVersion
from backend.app.progression.service import path_label
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import path_member

router = APIRouter(prefix="/groups/{group_id}/students/{student_id}/placement", tags=["Student placement"])
Offset = Annotated[int, Query(ge=0, le=100_000)]
Search = Annotated[str, Query(max_length=160)]
READ = Permission.SECTION_PLACEMENT_READ
MANAGE = Permission.SECTION_PLACEMENT_MANAGE


def lock_sections(session, actor, student, source_id, target_id, readmission_id):
    destination = section_path(session, actor, student, target_id, MANAGE, active=True)
    previous = section_path(session, actor, student, source_id, MANAGE) if source_id else None
    if source_id == target_id:
        raise HTTPException(422, "Choose a different section")
    sections = [destination[0]]
    if previous is not None:
        if readmission_id is None and previous[0].semester_id != destination[0].semester_id:
            raise HTTPException(422, "Reassignment is limited to another section in the current semester")
        sections.append(previous[0])
    for section in sorted(sections, key=lambda item: item.id):
        lock_versioned(session, section)
    require_active(destination)
    if readmission_id and previous:
        source_term = path_member(previous, Semester)
        target_term = path_member(destination, Semester)
        session.refresh(source_term)
        session.refresh(target_term)
        if (
            path_member(previous, AcademicYear).regulation_id
            != path_member(destination, AcademicYear).regulation_id
            or source_term.ends_on >= target_term.starts_on
        ):
            raise HTTPException(422, "Choose a later semester in the student's regulation for readmission")
    # Rollover takes section locks before the shared student lock.
    scoped_student(session, actor, student.group_id, student.id, MANAGE, lock=True)


def require_movable(session, student, source_id, movement_id, target_id, readmission_id):
    if current_position(session, student) != (source_id, movement_id):
        raise HTTPException(409, "The student's placement changed. Start from the current placement")
    hold = placement_hold(session, student, source_id)
    if hold:
        raise HTTPException(409, hold)
    require_readmission(session, student, readmission_id)
    ensure_seats(session, target_id, student.group_id)


def linked_request(session, student, change_id):
    row = session.execute(requests_for(student).where(SectionChange.id == change_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "Section change not found")
    return row


@router.get("", response_model=PlacementsView)
def placements(
    group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    student, application = scoped_student(session, actor, group_id, student_id, READ)
    source, movement = current_position(session, student)
    hold = placement_hold(session, student, source)
    records = session.execute(
        requests_for(student)
        .order_by(Approval.submitted_at.desc(), SectionChange.id)
        .offset(offset)
        .limit(26)
    ).all()
    return PlacementsView(
        name=application.applicant_name,
        registration_number=student.registration_number,
        current_section=section_name(session, actor, student, source, READ),
        current_movement_id=movement,
        available_readmission_id=available_readmission(session, student) if not hold else None,
        held_reason=hold,
        can_request=not hold
        and {MANAGE, Permission.APPROVAL_SUBMIT} <= actor.access.permissions
        and not active_request(session, student),
        items=[change_view(session, actor, student, *row, READ) for row in records[:25]],
        has_more=len(records) > 25,
    )


@router.get("/destinations", response_model=list[SectionChoice])
def choices(
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    readmission_id: RecordId | None = None,
):
    student, _ = scoped_student(session, actor, group_id, student_id, READ)
    source, _ = current_position(session, student)
    require_readmission(session, student, readmission_id)
    occupied = allocated_students(Section.id, group_id).correlate(Section).scalar_subquery()
    query = (
        path_query(Kind.SECTION, group_id)
        .outerjoin(
            SectionCapacity,
            (SectionCapacity.section_id == Section.id) & (SectionCapacity.group_id == group_id),
        )
        .add_columns(SectionCapacity.capacity, occupied)
        .where(
            Institution.id == student.institution_id,
            *(CATALOG[node].model.active.is_(True) for node in ancestry(Kind.SECTION)),
            or_(SectionCapacity.capacity.is_(None), occupied < SectionCapacity.capacity),
        )
    )
    if source:
        previous = section_path(session, actor, student, source, READ)
        if readmission_id:
            query = query.where(
                AcademicYear.regulation_id == path_member(previous, AcademicYear).regulation_id,
                Semester.starts_on > path_member(previous, Semester).ends_on,
            )
        else:
            query = query.where(Section.semester_id == previous[0].semester_id, Section.id != previous[0].id)
    if q:
        query = query.where(Section.name.icontains(q, autoescape=True))
    choices = session.execute(query.order_by(Section.name, Section.id).limit(100))
    return [
        SectionChoice(
            id=path[0].id,
            name=path_label(path[:-2]),
            available_seats=path[-2] - path[-1] if path[-2] is not None else None,
        )
        for path in choices
    ]


@router.post("/requests", response_model=SectionChangeView, status_code=201)
def request_placement(
    body: ChangeInput,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, _ = scoped_student(session, actor, group_id, student_id, MANAGE)
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, student.institution_id)
    lock_sections(
        session, actor, student, body.source_section_id, body.target_section_id, body.readmission_id
    )
    require_movable(
        session,
        student,
        body.source_section_id,
        body.source_movement_id,
        body.target_section_id,
        body.readmission_id,
    )
    if active_request(session, student):
        raise HTTPException(409, "A section change is already awaiting review or application")
    approval, template = start_request(
        session,
        actor,
        group_id,
        student.institution_id,
        SECTION_PLACEMENT,
        f"Section placement · {student.id[:8].upper()}",
    )
    change = SectionChange(
        id=approval.id,
        group_id=group_id,
        institution_id=student.institution_id,
        student_id=student.id,
        **body.model_dump(),
    )
    session.add(change)
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        "section.placement_requested",
        student.id,
        institution_id=student.institution_id,
        data={"approval_id": approval.id, "readmission_id": change.readmission_id},
    )
    result = change_view(session, actor, student, change, approval, MANAGE)
    commit(session)
    return result


@router.post("/requests/{change_id}/apply", response_model=SectionChangeView)
def apply_placement(
    body: DecisionVersion,
    group_id: str,
    student_id: RecordId,
    change_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, _ = scoped_student(session, actor, group_id, student_id, MANAGE)
    change, approval = linked_request(session, student, change_id)
    if approval.status != "approved" or approval.version != body.version or change.closed_at:
        raise HTTPException(409, "Apply the current approved section change")
    if change.applied_at is None:
        lock_sections(
            session, actor, student, change.source_section_id, change.target_section_id, change.readmission_id
        )
        session.refresh(change)
        if change.closed_at:
            raise HTTPException(409, "This section change was closed")
        if change.applied_at is None:
            require_movable(
                session,
                student,
                change.source_section_id,
                change.source_movement_id,
                change.target_section_id,
                change.readmission_id,
            )
            change.applied_at = utcnow()
            session.flush()
            insert = insert_on_conflict(session, CurrentPlacement).values(
                student_id=student.id,
                section_id=change.target_section_id,
                section_change_id=change.id,
                rollover_id=None,
            )
            session.execute(
                insert.on_conflict_do_update(
                    index_elements=[CurrentPlacement.student_id],
                    set_={
                        "section_id": insert.excluded.section_id,
                        "section_change_id": change.id,
                        "rollover_id": None,
                    },
                )
            )
            actor.record(
                session,
                request,
                group_id,
                "section.placement_applied",
                student.id,
                institution_id=student.institution_id,
                data={
                    "approval_id": change.id,
                    "previous_section": change.source_section_id,
                    "current_section": change.target_section_id,
                    "readmission_id": change.readmission_id,
                },
            )
    result = change_view(session, actor, student, change, approval, MANAGE)
    commit(session)
    return result


@router.post("/requests/{change_id}/close", response_model=SectionChangeView)
def close_placement(
    body: CloseInput,
    group_id: str,
    student_id: RecordId,
    change_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, _ = scoped_student(session, actor, group_id, student_id, MANAGE, lock=True)
    change, approval = linked_request(session, student, change_id)
    if approval.status != "approved" or approval.version != body.version or change.applied_at:
        raise HTTPException(409, "Close a reviewed section change before it is applied")
    if change.closed_at is None:
        change.closed_at = utcnow()
        change.closure_reason = body.reason
        actor.record(
            session,
            request,
            group_id,
            "section.placement_closed",
            student.id,
            institution_id=student.institution_id,
            data={"approval_id": change.id},
        )
    elif change.closure_reason != body.reason:
        raise HTTPException(409, "This section change is already closed")
    result = change_view(session, actor, student, change, approval, MANAGE)
    commit(session)
    return result

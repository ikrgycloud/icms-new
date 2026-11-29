from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy import or_, select

from backend.app.academics.capacity import SeatAvailability, SectionCapacity, ensure_seats, seat_status
from backend.app.academics.models import Regulation, Section, Semester
from backend.app.admissions.models import Student
from backend.app.core.database import Database, commit, lock_versioned, utcnow
from backend.app.core.schemas import Page
from backend.app.directory.catalog import Kind, path_query, require_active, scope_filter
from backend.app.governance.models import Approval
from backend.app.governance.service import (
    ACADEMIC_ROLLOVER,
    ROLLOVER_REVERSAL,
    record_submission,
    start_request,
)
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.progression.evaluation import (
    current_policy,
    evaluate,
    preview_token,
    rollup,
    transition_kind,
    transition_paths,
)
from backend.app.progression.models import ProgressionPolicy, Rollover, RolloverMember, RolloverReversal
from backend.app.progression.schemas import (
    DecisionVersion,
    PlacementHistory,
    PolicyInput,
    PolicyView,
    PreviewInput,
    PreviewView,
    ReversalInput,
    RolloverReport,
    RolloverView,
    SubmitInput,
)
from backend.app.progression.service import (
    latest_reversal,
    moves_for,
    path_label,
    placement_history,
    report_rows,
    reversal_view,
    rollover_context,
    rollover_view,
    scoped_rollovers,
    update_placements,
)
from backend.app.teaching.schemas import Input, RecordId
from backend.app.teaching.scope import academic_choices, authorized_path, institution_id, path_member

router = APIRouter(prefix="/groups/{group_id}/progression", tags=["Academic progression"])
Offset = Annotated[int, Query(ge=0, le=100_000)]
Search = Annotated[str, Query(max_length=160)]


class ReversalExecution(DecisionVersion):
    reversal_id: RecordId


class SectionCapacityInput(Input):
    capacity: int | None = Field(gt=0, le=2147483647)
    version: int = Field(ge=0)


@router.get("/sections")
def sections(group_id: str, actor: CurrentActor, session: Database, q: Search = ""):
    return academic_choices(session, actor, group_id, Kind.SECTION, q, permission=Permission.PROGRESSION_READ)


@router.get("/sections/{section_id}/destinations")
def destinations(group_id: str, section_id: RecordId, actor: CurrentActor, session: Database, q: Search = ""):
    source = authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.PROGRESSION_READ)
    access = actor.require(group_id, Permission.PROGRESSION_READ)
    candidates = scope_filter(
        path_query(Kind.SECTION, group_id), Kind.SECTION, access.scope_kind, access.scope_id
    )
    candidates = (
        candidates.where(
            Regulation.id == path_member(source, Regulation).id,
            Semester.starts_on > path_member(source, Semester).ends_on,
            or_(Section.name.icontains(q, autoescape=True), Semester.name.icontains(q, autoescape=True)),
        )
        .order_by(Semester.starts_on, Section.name, Section.id)
        .limit(100)
    )
    return [
        {"id": choice[0].id, "name": path_label(choice), "active": all(node.active for node in choice)}
        for choice in session.execute(candidates)
    ]


@router.get("/sections/{section_id}/policy", response_model=PolicyView | None)
def policy(group_id: str, section_id: RecordId, actor: CurrentActor, session: Database):
    path = authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.PROGRESSION_READ)
    return session.get(ProgressionPolicy, path_member(path, Regulation).id)


@router.get("/sections/{section_id}/capacity", response_model=SeatAvailability)
def section_capacity(group_id: str, section_id: RecordId, actor: CurrentActor, session: Database):
    authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.PROGRESSION_READ)
    return seat_status(session, section_id, group_id)


@router.put("/sections/{section_id}/capacity", response_model=SeatAvailability)
def update_section_capacity(
    body: SectionCapacityInput,
    group_id: str,
    section_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    path = authorized_path(
        session, actor, group_id, Kind.SECTION, section_id, Permission.PROGRESSION_MANAGE, active=True
    )
    lock_versioned(session, path[0])
    require_active(path)
    current = seat_status(session, section_id, group_id)
    if current.version != body.version:
        raise HTTPException(409, "Reload the current section capacity")
    if body.capacity is not None and body.capacity < current.allocated:
        raise HTTPException(409, "Capacity cannot be lower than the assigned student count")
    if current.capacity == body.capacity:
        return current
    record = session.get(SectionCapacity, section_id)
    if record is None:
        record = SectionCapacity(
            section_id=section_id, group_id=group_id, institution_id=institution_id(path)
        )
        session.add(record)
    record.capacity = body.capacity
    record.version = current.version + 1
    actor.record(
        session,
        request,
        group_id,
        "section.capacity_changed",
        section_id,
        institution_id=institution_id(path),
        data={
            "previous_capacity": current.capacity,
            "capacity": record.capacity,
            "allocated": current.allocated,
            "version": record.version,
        },
    )
    session.flush()
    result = seat_status(session, section_id, group_id)
    commit(session)
    return result


@router.put("/sections/{section_id}/policy", response_model=PolicyView)
def update_policy(
    body: PolicyInput,
    group_id: str,
    section_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    path = authorized_path(
        session,
        actor,
        group_id,
        Kind.SECTION,
        section_id,
        Permission.PROGRESSION_MANAGE,
        active=True,
    )
    regulation = path_member(path, Regulation)
    lock_versioned(session, regulation)
    record = session.get(ProgressionPolicy, regulation.id)
    if body.version != (record.version if record else 0):
        raise HTTPException(409, "Reload the current progression policy")
    settings = body.model_dump(exclude={"version"})
    if record is None:
        record = ProgressionPolicy(regulation_id=regulation.id, version=1, **settings)
        session.add(record)
    else:
        for key, value in settings.items():
            setattr(record, key, value)
        record.version += 1
    result = PolicyView.model_validate(record)
    actor.record(
        session,
        request,
        group_id,
        "progression.policy_saved",
        regulation.id,
        institution_id=institution_id(path),
        data=result.model_dump(mode="json"),
    )
    commit(session)
    return result


def evaluate_for_request(session, actor, group_id, source_id, body, *, lock=False):
    if body.exceptions:
        actor.require(group_id, Permission.PROGRESSION_OVERRIDE)
    source, target = transition_paths(
        session,
        actor,
        group_id,
        source_id,
        body.target_section_id,
        Permission.PROGRESSION_MANAGE,
        lock=lock,
    )
    applied_policy = current_policy(session, source)
    rows = evaluate(session, group_id, source, applied_policy, body.exceptions)
    token = preview_token(source_id, target[0].id, applied_policy, rows)
    return source, target, applied_policy, rows, token


@router.post("/sections/{section_id}/preview", response_model=PreviewView)
def preview(
    body: PreviewInput,
    group_id: str,
    section_id: RecordId,
    actor: CurrentActor,
    session: Database,
    offset: Offset = 0,
):
    source, target, applied_policy, rows, token = evaluate_for_request(
        session, actor, group_id, section_id, body
    )
    return {
        "items": rows[offset : offset + 25],
        "has_more": len(rows) > offset + 25,
        "summary": rollup(row.outcome for row in rows),
        "policy": applied_policy,
        "preview_token": token,
        "transition": transition_kind(source, target),
        "destination_capacity": seat_status(session, target[0].id, group_id),
    }


@router.post("/sections/{section_id}/rollovers", response_model=RolloverView, status_code=201)
def submit(
    body: SubmitInput,
    group_id: str,
    section_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    source, target, applied_policy, rows, token = evaluate_for_request(
        session, actor, group_id, section_id, body, lock=True
    )
    inst_id = institution_id(source)
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, inst_id)
    if token != body.preview_token:
        raise HTTPException(409, "The roster or its eligibility changed. Prepare a fresh preview")
    stats = rollup(row.outcome for row in rows)
    if not stats["eligible"] and not stats["exception"]:
        raise HTTPException(409, "The rollover needs at least one eligible or exception student")
    ensure_seats(session, target[0].id, group_id, stats["eligible"] + stats["exception"])
    approval, template = start_request(
        session,
        actor,
        group_id,
        inst_id,
        ACADEMIC_ROLLOVER,
        f"Academic rollover · {section_id[:8].upper()}",
    )
    rollover = Rollover(
        id=approval.id,
        group_id=group_id,
        institution_id=inst_id,
        source_section_id=section_id,
        target_section_id=target[0].id,
        student_count=len(rows),
        policy=applied_policy.model_dump(mode="json"),
    )
    session.add(rollover)
    session.flush()
    session.add_all(
        [
            RolloverMember(
                rollover_id=rollover.id,
                student_id=row.id,
                position=position,
                **row.model_dump(exclude={"id", "name", "registration_number"}),
            )
            for position, row in enumerate(rows, 1)
        ]
    )
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        "progression.submitted",
        rollover.id,
        institution_id=inst_id,
        data={
            "source": section_id,
            "target": target[0].id,
            "policy_version": applied_policy.version,
            **stats,
        },
    )
    result = rollover_view(session, rollover, approval, source, target)
    commit(session)
    return result


@router.get("/sections/{section_id}/rollovers", response_model=Page[RolloverView])
def section_rollovers(
    group_id: str, section_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.PROGRESSION_READ)
    records = session.execute(
        scoped_rollovers(group_id)
        .where(Rollover.source_section_id == section_id)
        .order_by(Approval.submitted_at.desc(), Rollover.id)
        .offset(offset)
        .limit(26)
    ).all()
    items = []
    for run, approval in records[:25]:
        source, target = transition_paths(
            session,
            actor,
            group_id,
            section_id,
            run.target_section_id,
            Permission.PROGRESSION_READ,
            active=False,
        )
        items.append(rollover_view(session, run, approval, source, target))
    return {"items": items, "has_more": len(records) > 25}


@router.get("/rollovers/{rollover_id}", response_model=RolloverReport)
def report(group_id: str, rollover_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    run, approval, source, target = rollover_context(
        session, actor, group_id, rollover_id, Permission.PROGRESSION_READ
    )
    return report_rows(session, run, rollover_view(session, run, approval, source, target), offset)


@router.post("/rollovers/{rollover_id}/apply", response_model=RolloverView)
def apply(
    body: DecisionVersion,
    group_id: str,
    rollover_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    run, approval, source, target = rollover_context(
        session, actor, group_id, rollover_id, Permission.PROGRESSION_EXECUTE, lock=True
    )
    if body.version != approval.version or approval.status != "approved":
        raise HTTPException(409, "Apply the current approved rollover")
    if run.applied_at is None:
        moves = moves_for(session, run)
        ensure_seats(session, run.target_section_id, group_id, len(moves))
        run.applied_at = utcnow()
        update_placements(session, moves)
        actor.record(
            session,
            request,
            group_id,
            "progression.applied",
            run.id,
            institution_id=run.institution_id,
            data={"moved_students": len(moves)},
        )
    result = rollover_view(session, run, approval, source, target)
    commit(session)
    return result


@router.post("/rollovers/{rollover_id}/reversals", response_model=RolloverView, status_code=201)
def request_reversal(
    body: ReversalInput,
    group_id: str,
    rollover_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    run, approval, source, target = rollover_context(
        session, actor, group_id, rollover_id, Permission.PROGRESSION_EXECUTE, lock=True
    )
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, run.institution_id)
    if not run.applied_at or body.version != approval.version:
        raise HTTPException(409, "Use the current applied rollover")
    previous = reversal_view(latest_reversal(session, run))
    if previous and (previous["applied_at"] or previous["status"] in {"pending", "approved"}):
        raise HTTPException(409, "This rollover already has a current reversal")
    moves_for(session, run, reversal=True)
    requested, template = start_request(
        session,
        actor,
        group_id,
        run.institution_id,
        ROLLOVER_REVERSAL,
        f"Rollover reversal · {run.id[:8].upper()}",
    )
    session.add(
        RolloverReversal(
            id=requested.id,
            rollover_id=run.id,
            group_id=group_id,
            institution_id=run.institution_id,
            reason=body.reason,
        )
    )
    record_submission(session, request, actor, requested, template)
    actor.record(
        session,
        request,
        group_id,
        "progression.reversal_requested",
        run.id,
        institution_id=run.institution_id,
        data={"approval_id": requested.id},
    )
    result = rollover_view(session, run, approval, source, target)
    commit(session)
    return result


@router.post("/rollovers/{rollover_id}/reverse", response_model=RolloverView)
def reverse(
    body: ReversalExecution,
    group_id: str,
    rollover_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    run, approval, source, target = rollover_context(
        session, actor, group_id, rollover_id, Permission.PROGRESSION_EXECUTE, lock=True
    )
    record = latest_reversal(session, run)
    if not record:
        raise HTTPException(409, "Request and approve a reversal first")
    reversal, reversal_approval = record
    if (
        reversal.id != body.reversal_id
        or reversal_approval.version != body.version
        or reversal_approval.status != "approved"
    ):
        raise HTTPException(409, "Use the current approved reversal")
    if reversal.applied_at is None:
        moves = moves_for(session, run, reversal=True)
        ensure_seats(session, run.source_section_id, group_id, len(moves))
        reversal.applied_at = utcnow()
        update_placements(session, moves)
        actor.record(
            session,
            request,
            group_id,
            "progression.reversed",
            run.id,
            institution_id=run.institution_id,
            data={"approval_id": reversal.id, "moved_students": len(moves)},
        )
    result = rollover_view(session, run, approval, source, target)
    commit(session)
    return result


@router.get("/students/{student_id}/history", response_model=Page[PlacementHistory])
def history(group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    inst_id = institution_scope(session, actor, group_id, Permission.PROGRESSION_READ)
    student = session.scalar(select(Student).where(Student.id == student_id, Student.group_id == group_id))
    if student is None or inst_id and student.institution_id != inst_id:
        raise HTTPException(404, "Student not found")
    return placement_history(session, actor, student, Permission.PROGRESSION_READ, offset)

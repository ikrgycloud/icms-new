from collections import Counter
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from backend.app.core.database import Database, commit, lock_versioned, uid, utcnow
from backend.app.core.schemas import Page
from backend.app.directory.catalog import Kind, require_active
from backend.app.directory.models import Campus, Room
from backend.app.faculty.service import faculty_on_sessions
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.teaching.models import CurriculumCourse
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import authorized_path, institution_id, lock_institution, path_member
from backend.app.teaching.service import lock_offering, offering_context
from backend.app.timetable.corrections import correction_history, create_correction
from backend.app.timetable.models import Attendance, AttendancePolicy, TeachingSession
from backend.app.timetable.reporting import eligibility, totals
from backend.app.timetable.schemas import (
    AttendanceInput,
    AttendanceSheet,
    AttendanceSummary,
    Cancel,
    CorrectionInput,
    CorrectionView,
    EligibilityView,
    PolicyInput,
    PolicyView,
    Reschedule,
    RoomChoice,
    SessionInput,
    SessionKind,
    SessionView,
)
from backend.app.timetable.service import (
    attendance_roster,
    attendance_view,
    check_period,
    check_schedule_version,
    lock_campus,
    recent_sessions,
    session_context,
    session_view,
)

router = APIRouter(prefix="/groups/{group_id}/timetable", tags=["Teaching timetable and attendance"])
Offset = Annotated[int, Query(ge=0, le=100_000)]
Search = Annotated[str, Query(max_length=160)]


@router.get(
    "/sections/{section_id}/rooms", response_model=list[RoomChoice], response_model_exclude_unset=True
)
def rooms(
    group_id: str,
    section_id: RecordId,
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    session_kind: SessionKind | None = None,
):
    path = authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.ACADEMIC_READ)
    campus = path_member(path, Campus)
    query = select(Room).where(
        Room.campus_id == campus.id,
        Room.active.is_(True),
        Room.name.icontains(q, autoescape=True),
    )
    if session_kind == "laboratory":
        query = query.where(Room.room_kind == "laboratory")
    rows = session.scalars(query.order_by(Room.name, Room.id).limit(100))
    if session_kind:
        return [
            {"id": row.id, "name": row.name, "room_kind": row.room_kind, "room_capacity": row.room_capacity}
            for row in rows
        ]
    return [{"id": row.id, "name": row.name} for row in rows]


@router.get("/sections/{section_id}/sessions", response_model=Page[SessionView])
def timetable(
    group_id: str,
    section_id: RecordId,
    actor: CurrentActor,
    session: Database,
    offset: Offset = 0,
    session_kind: SessionKind | None = None,
):
    authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.ACADEMIC_READ)
    return recent_sessions(session, section_id, offset, session_kind)


@router.post("/sessions", response_model=SessionView, status_code=201)
def create_session(
    body: SessionInput, group_id: str, actor: CurrentActor, session: Database, request: Request
):
    offering, path = offering_context(
        session, actor, group_id, body.offering_id, Permission.ACADEMIC_SCHEDULE, active=True
    )
    lock_institution(session, path)
    campus = lock_campus(session, path)
    kind = body.session_kind or "lecture"
    room = check_period(session, path, offering, body, campus, kind)
    meeting = TeachingSession(id=uid(), session_kind=kind, **body.model_dump(exclude={"session_kind"}))
    session.add(meeting)
    return save_period(session, actor, request, group_id, path, meeting, offering, room, "session.scheduled")


@router.patch("/sessions/{session_id}", response_model=SessionView)
def reschedule(
    body: Reschedule,
    group_id: str,
    session_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    meeting, offering, path = session_context(
        session, actor, group_id, session_id, Permission.ACADEMIC_SCHEDULE
    )
    lock_institution(session, path)
    campus = lock_campus(session, path)
    check_schedule_version(session, meeting, body.version)
    kind = body.session_kind or meeting.session_kind
    room = check_period(session, path, offering, body, campus, kind, meeting_id=meeting.id)
    for key, value in body.model_dump(exclude={"version", "session_kind"}).items():
        setattr(meeting, key, value)
    meeting.session_kind = kind
    meeting.version += 1
    return save_period(
        session, actor, request, group_id, path, meeting, offering, room, "session.rescheduled"
    )


@router.post("/sessions/{session_id}/cancel", response_model=SessionView)
def cancel(
    body: Cancel,
    group_id: str,
    session_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    meeting, offering, path = session_context(
        session, actor, group_id, session_id, Permission.ACADEMIC_SCHEDULE
    )
    lock_institution(session, path)
    lock_campus(session, path)
    check_schedule_version(session, meeting, body.version)
    meeting.cancelled_at = utcnow()
    meeting.version += 1
    room = session.get(Room, meeting.room_id)
    return save_period(session, actor, request, group_id, path, meeting, offering, room, "session.cancelled")


def save_period(session, actor, request, group_id, path, meeting, offering, room, action):
    actor.record(
        session,
        request,
        group_id,
        action,
        meeting.id,
        institution_id=institution_id(path),
        data={
            "offering_id": offering.id,
            "room_id": meeting.room_id,
            "date": meeting.session_date.isoformat(),
            "session_kind": meeting.session_kind,
            "room_capacity": room.room_capacity,
        },
    )
    snapshot = session.get(CurriculumCourse, (offering.curriculum_id, offering.course_id))
    faculties = faculty_on_sessions(session, [meeting.id])
    result = session_view(meeting, snapshot, room, faculty=faculties.get(meeting.id, ()))
    commit(session)
    return result


@router.get("/sessions/{session_id}/attendance", response_model=AttendanceSheet)
def attendance(group_id: str, session_id: RecordId, actor: CurrentActor, session: Database):
    meeting, offering, path = session_context(
        session, actor, group_id, session_id, Permission.ATTENDANCE_READ
    )
    roster = attendance_roster(session, meeting, offering, group_id, institution_id(path))
    return attendance_view(meeting, roster)


@router.put("/sessions/{session_id}/attendance", response_model=AttendanceSheet)
def save_attendance(
    body: AttendanceInput,
    group_id: str,
    session_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    meeting, offering, path = session_context(
        session, actor, group_id, session_id, Permission.ATTENDANCE_RECORD
    )
    require_active(path)
    lock_offering(session, offering)
    lock_versioned(session, meeting)
    if meeting.version != body.version:
        raise HTTPException(409, "The attendance sheet has changed. Refresh and try again")
    if meeting.cancelled_at or meeting.finalized_at:
        raise HTTPException(409, "Attendance for a cancelled or finalized session is locked")
    inst_id = institution_id(path)
    roster = attendance_roster(session, meeting, offering, group_id, inst_id)
    proposed = {row.student_id: row.mark for row in body.marks}
    if len(proposed) != len(body.marks):
        raise HTTPException(422, "Provide one mark per student")
    if set(proposed) != {student.id for student, _, _, _ in roster}:
        raise HTTPException(
            409, "The attendance roster changed. Reload and mark every student on the new roster"
        )
    updated = []
    for student, name, mark, _ in roster:
        if mark is None:
            mark = Attendance(session_id=meeting.id, student_id=student.id, mark=proposed[student.id])
            session.add(mark)
        else:
            mark.mark = proposed[student.id]
        updated.append((student, name, mark, mark.mark))
    session.flush()
    meeting.version += 1
    if body.finalize:
        meeting.finalized_at = utcnow()
    actor.record(
        session,
        request,
        group_id,
        "attendance.finalized" if body.finalize else "attendance.saved",
        meeting.id,
        institution_id=inst_id,
        data={mark.value: count for mark, count in Counter(proposed.values()).items()},
    )
    result = attendance_view(meeting, updated)
    commit(session)
    return result


@router.get("/sessions/{session_id}/attendance-corrections", response_model=Page[CorrectionView])
def corrections(
    group_id: str, session_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    meeting, _, _ = session_context(session, actor, group_id, session_id, Permission.ATTENDANCE_READ)
    return correction_history(session, group_id, meeting.id, offset)


@router.post("/sessions/{session_id}/attendance-corrections", response_model=CorrectionView, status_code=201)
def request_correction(
    body: CorrectionInput,
    group_id: str,
    session_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    meeting, _, path = session_context(session, actor, group_id, session_id, Permission.ATTENDANCE_RECORD)
    inst_id = institution_id(path)
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, inst_id)
    result = create_correction(session, request, actor, group_id, inst_id, meeting, body)
    commit(session)
    return result


@router.get("/offerings/{offering_id}/attendance-summary", response_model=Page[AttendanceSummary])
def summary(group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    _, path = offering_context(session, actor, group_id, offering_id, Permission.ATTENDANCE_READ)
    return totals(session, offering_id, group_id, institution_id(path), offset)


@router.get("/offerings/{offering_id}/attendance-eligibility", response_model=EligibilityView)
def attendance_eligibility(
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    offset: Offset = 0,
    shortages_only: bool = False,
):
    _, path = offering_context(session, actor, group_id, offering_id, Permission.ATTENDANCE_READ)
    policy = session.get(AttendancePolicy, offering_id)
    rows = eligibility(session, offering_id, group_id, institution_id(path), policy, offset, shortages_only)
    return {**rows, "policy": policy}


@router.put("/offerings/{offering_id}/attendance-policy", response_model=PolicyView)
def configure_attendance_policy(
    body: PolicyInput,
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    _, path = offering_context(
        session, actor, group_id, offering_id, Permission.ATTENDANCE_POLICY, active=True, lock=True
    )
    policy = session.get(AttendancePolicy, offering_id)
    if body.version != (policy.version if policy else 0):
        raise HTTPException(409, "The attendance policy changed. Reload the report and try again")
    values = body.model_dump(exclude={"version"})
    values["minimum_percent"] = body.minimum_percent.quantize(Decimal("0.01"))
    if policy is None:
        policy = AttendancePolicy(offering_id=offering_id, version=1, **values)
        session.add(policy)
    else:
        for key, value in values.items():
            setattr(policy, key, value)
        policy.version += 1
    actor.record(
        session,
        request,
        group_id,
        "attendance.policy_updated",
        offering_id,
        institution_id=institution_id(path),
        data={**body.model_dump(mode="json"), "version": policy.version},
    )
    commit(session)
    return policy

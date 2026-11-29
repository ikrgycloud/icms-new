from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select, update

from backend.app.admissions.models import Application, Student
from backend.app.core.database import Database, commit, utcnow
from backend.app.governance.models import Approval
from backend.app.governance.service import STUDENT_STANDING, record_submission, start_request
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.standing.models import StandingChange
from backend.app.standing.schemas import ApplyInput, ChangeInput, StandingChangeView, StandingView
from backend.app.standing.service import change_view, changes_for
from backend.app.standing.state import TRANSITIONS, standing_version
from backend.app.teaching.schemas import RecordId

router = APIRouter(
    prefix="/groups/{group_id}/students/{student_id}/standing", tags=["Student academic standing"]
)
Offset = Annotated[int, Query(ge=0, le=100_000)]


def scoped_student(session, actor, group_id, student_id, permission, *, lock=False):
    institution = institution_scope(session, actor, group_id, permission)
    query = (
        select(Student, Application.applicant_name)
        .join(
            Application,
            (Application.id == Student.application_id)
            & (Application.group_id == Student.group_id)
            & (Application.institution_id == Student.institution_id),
        )
        .where(Student.group_id == group_id, Student.id == student_id)
    )
    if institution:
        query = query.where(Student.institution_id == institution)
    row = session.execute(query).one_or_none()
    if row is None:
        raise HTTPException(404, "Student not found")
    student, name = row
    if lock:
        institution_scope(session, actor, group_id, permission, student.institution_id)
        # Registrar and progression mutations hold this same student row.
        session.execute(
            update(Student)
            .where(Student.id == student.id, Student.group_id == group_id)
            .values(registration_number=Student.registration_number)
            .execution_options(synchronize_session=False)
        )
    return student, name


def active_request(session, student):
    return session.scalar(
        changes_for(student)
        .with_only_columns(StandingChange.id)
        .where(StandingChange.applied_at.is_(None), Approval.status.in_(("pending", "approved")))
        .limit(1)
    )


@router.get("", response_model=StandingView)
def standing(group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    student, name = scoped_student(session, actor, group_id, student_id, Permission.STANDING_READ)
    status, version = standing_version(session, student.id)
    records = session.execute(
        changes_for(student)
        .order_by(Approval.submitted_at.desc(), StandingChange.id)
        .offset(offset)
        .limit(26)
    ).all()
    available = []
    if {
        Permission.STANDING_MANAGE,
        Permission.APPROVAL_SUBMIT,
    } <= actor.access.permissions and not active_request(session, student):
        available = [action for action, (old, _) in TRANSITIONS.items() if status in old]
    return {
        "student_id": student.id,
        "name": name,
        "registration_number": student.registration_number,
        "current_status": status,
        "current_version": version,
        "available_actions": available,
        "items": [change_view(*row) for row in records[:25]],
        "has_more": len(records) > 25,
    }


@router.post("/requests", response_model=StandingChangeView, status_code=201)
def request_change(
    body: ChangeInput,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.STANDING_MANAGE, lock=True)
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, student.institution_id)
    current, version = standing_version(session, student.id)
    allowed, target = TRANSITIONS[body.action]
    if version != body.current_version:
        raise HTTPException(409, "Reload the current academic standing")
    if current not in allowed:
        raise HTTPException(409, "This transition is unavailable for the student's current standing")
    if active_request(session, student):
        raise HTTPException(409, "A standing change is already awaiting review or application")
    approval, template = start_request(
        session,
        actor,
        group_id,
        student.institution_id,
        STUDENT_STANDING,
        f"Academic standing · {student.id[:8].upper()}",
    )
    change = StandingChange(
        id=approval.id,
        student_id=student.id,
        group_id=group_id,
        institution_id=student.institution_id,
        action=body.action,
        reason=body.reason,
        previous_status=current,
        target_status=target,
        previous_version=version,
    )
    session.add(change)
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        "standing.requested",
        student.id,
        institution_id=student.institution_id,
        data={"approval_id": change.id, "action": change.action},
    )
    result = change_view(change, approval)
    commit(session)
    return result


@router.post("/requests/{change_id}/apply", response_model=StandingChangeView)
def apply_change(
    body: ApplyInput,
    group_id: str,
    student_id: RecordId,
    change_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.STANDING_MANAGE, lock=True)
    row = session.execute(changes_for(student).where(StandingChange.id == change_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "Standing change not found")
    change, approval = row
    if approval.status != "approved" or body.version != approval.version:
        raise HTTPException(409, "Apply the current approved standing change")
    if change.applied_at is None:
        current, version = standing_version(session, student.id)
        if (current, version) != (change.previous_status, change.previous_version):
            raise HTTPException(409, "Standing changed since review. Submit a new request")
        change.applied_at = utcnow()
        change.applied_version = version + 1
        actor.record(
            session,
            request,
            group_id,
            "standing.applied",
            student.id,
            institution_id=student.institution_id,
            data={
                "approval_id": change.id,
                "action": change.action,
                "previous": current,
                "current": change.target_status,
            },
        )
    result = change_view(change, approval)
    commit(session)
    return result

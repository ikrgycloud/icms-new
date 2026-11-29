from sqlalchemy import select

from backend.app.admissions.models import Student
from backend.app.core.database import iso_utc
from backend.app.governance.models import Approval
from backend.app.identity.permissions import Permission
from backend.app.standing.models import StandingChange
from backend.app.standing.schemas import StandingReview


def changes_for(student):
    return (
        select(StandingChange, Approval)
        .join(Approval, (Approval.id == StandingChange.id) & (Approval.group_id == StandingChange.group_id))
        .where(
            StandingChange.student_id == student.id,
            StandingChange.group_id == student.group_id,
            StandingChange.institution_id == student.institution_id,
        )
    )


def active_request(session, student):
    return session.scalar(
        changes_for(student)
        .with_only_columns(StandingChange.id)
        .where(StandingChange.applied_at.is_(None), Approval.status.in_(("pending", "approved")))
        .limit(1)
    )


def change_view(change, approval):
    return {
        "id": change.id,
        "action": change.action,
        "previous_status": change.previous_status,
        "target_status": change.target_status,
        "reason": change.reason,
        "status": "applied" if change.applied_at else approval.status,
        "version": approval.version,
        "submitted_at": iso_utc(approval.submitted_at),
        "applied_at": iso_utc(change.applied_at) if change.applied_at else None,
    }


def standing_review(session, actor, approval):
    if Permission.STANDING_READ not in actor.access.permissions:
        return None
    change = session.get(StandingChange, approval.id)
    if (
        change is None
        or change.group_id != approval.group_id
        or change.institution_id != approval.institution_id
    ):
        return None
    student = session.get(Student, change.student_id)
    return StandingReview(
        student_id=student.id,
        registration_number=student.registration_number,
        previous_status=change.previous_status,
        target_status=change.target_status,
        reason=change.reason,
    )

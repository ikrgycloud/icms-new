from fastapi import HTTPException
from sqlalchemy import select, update

from backend.app.core.database import iso_utc, uid
from backend.app.governance.models import Approval, Decision, Template
from backend.app.identity.permissions import Permission

ADMISSIONS = "admissions"
ATTENDANCE_CORRECTION = "attendance-correction"
ASSESSMENT_RESULTS = "assessment-results"
COURSE_COMPLETION = "course-completion"
ACADEMIC_ROLLOVER = "academic-rollover"
ROLLOVER_REVERSAL = "rollover-reversal"
STUDENT_STANDING = "student-standing"
GRADUATION = "graduation"
SECTION_PLACEMENT = "section-placement"


def latest_template(session, group_id, key):
    return session.scalar(
        select(Template)
        .where(Template.group_id == group_id, Template.key == key)
        .order_by(Template.version.desc())
        .limit(1)
    )


def start_request(session, actor, group_id, institution_id, key, title):
    template = latest_template(session, group_id, key)
    if template is None:
        raise HTTPException(409, "Publish an approval template before submitting this request")
    row = Approval(
        id=uid(),
        group_id=group_id,
        institution_id=institution_id,
        template_id=template.id,
        submitted_by=actor.user.id,
        title=title,
    )
    session.add(row)
    session.flush()
    return row, template


def record_submission(session, request, actor, row, template):
    actor.record(
        session,
        request,
        row.group_id,
        "approval.submitted",
        row.id,
        institution_id=row.institution_id,
        data={"template": template.key, "template_version": template.version},
    )


def show_template(template):
    return {
        "id": template.id,
        "key": template.key,
        "name": template.name,
        "version": template.version,
        "stages": template.stages,
    }


def permitted_actions(actor, row, template, prior_actors: set[str]):
    if row.status != "pending":
        return []
    if row.submitted_by == actor.user.id:
        return ["cancel"] if Permission.APPROVAL_SUBMIT in actor.access.permissions else []
    if template.key == ATTENDANCE_CORRECTION and Permission.ATTENDANCE_READ not in actor.access.permissions:
        return []
    required_role = template.stages[row.stage]["role_id"]
    if (
        Permission.APPROVAL_DECIDE not in actor.access.permissions
        or required_role is not None
        and required_role != actor.access.role_id
        or actor.user.id in prior_actors
    ):
        return []
    return ["approve", "return", "reject"]


def show_request(row, template, institution_name):
    return {
        "id": row.id,
        "title": row.title,
        "institution_id": row.institution_id,
        "institution_name": institution_name,
        "submitted_by": row.submitted_by,
        "submitted_at": iso_utc(row.submitted_at),
        "status": row.status,
        "version": row.version,
        "stage": row.stage,
        "current_stage": template.stages[row.stage]["label"],
        "template": show_template(template),
    }


def decide(session, actor, row, template, data, permitted):
    if data.version != row.version or row.status != "pending":
        raise HTTPException(409, "This request changed. Reload it and try again")
    if data.action not in permitted:
        raise HTTPException(403, "Your active role cannot make this decision")
    stage = row.stage
    status = {"approve": "approved", "reject": "rejected", "return": "returned", "cancel": "cancelled"}[
        data.action
    ]
    if data.action == "approve" and stage + 1 < len(template.stages):
        status = "pending"
        stage += 1
    changed = session.scalar(
        update(Approval)
        .where(
            Approval.group_id == row.group_id,
            Approval.id == row.id,
            Approval.version == data.version,
        )
        .values(status=status, stage=stage, version=data.version + 1)
        .returning(Approval.id)
        .execution_options(synchronize_session=False)
    )
    if changed is None:
        raise HTTPException(409, "This request changed. Reload it and try again")
    session.add(
        Decision(
            id=uid(),
            group_id=row.group_id,
            request_id=row.id,
            stage=row.stage,
            actor_id=actor.user.id,
            role=actor.access.role,
            action=data.action,
            reason=data.reason,
        )
    )
    return status

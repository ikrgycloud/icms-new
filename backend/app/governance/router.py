from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import func, select

from backend.app.admissions.models import Application
from backend.app.admissions.service import sync_approval
from backend.app.assessments.course_models import CourseResultBatch
from backend.app.assessments.course_service import course_review
from backend.app.assessments.reviews import can_review_results, review_context, sync_result_review
from backend.app.core.database import Database, commit, iso_utc, uid
from backend.app.core.schemas import Named, Page
from backend.app.directory.models import Institution
from backend.app.governance.models import Approval, Decision, Template
from backend.app.governance.schemas import (
    ApprovalDetail,
    ApprovalView,
    DecisionInput,
    RequestInput,
    TemplateInput,
    TemplateView,
)
from backend.app.governance.service import (
    ACADEMIC_ROLLOVER,
    ADMISSIONS,
    ASSESSMENT_RESULTS,
    ATTENDANCE_CORRECTION,
    COURSE_COMPLETION,
    GRADUATION,
    ROLLOVER_REVERSAL,
    SECTION_PLACEMENT,
    STUDENT_STANDING,
    decide,
    latest_template,
    permitted_actions,
    record_submission,
    show_request,
    show_template,
    start_request,
)
from backend.app.graduation.service import graduation_review
from backend.app.identity.models import Role
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.placements.service import placement_review
from backend.app.progression.service import rollover_review, validate_reviewer_scope
from backend.app.standing.models import StandingChange
from backend.app.standing.service import standing_review
from backend.app.timetable.corrections import find_correction

router = APIRouter(prefix="/groups/{group_id}/approvals", tags=["Approvals"])


@router.get("/templates", response_model=list[TemplateView])
def templates(group_id: str, actor: CurrentActor, session: Database):
    access = actor.tenant(group_id)
    if not {Permission.APPROVAL_CONFIGURE, Permission.APPROVAL_SUBMIT} & access.permissions:
        raise HTTPException(403, "Your active role cannot read approval templates")
    latest = (
        select(Template.key, func.max(Template.version).label("current_version"))
        .where(Template.group_id == group_id)
        .group_by(Template.key)
        .subquery()
    )
    return [
        show_template(row)
        for row in session.scalars(
            select(Template)
            .join(latest, (latest.c.key == Template.key) & (latest.c.current_version == Template.version))
            .where(Template.group_id == group_id)
            .order_by(Template.name)
        )
    ]


@router.post("/templates", status_code=201, response_model=TemplateView)
def create_template(
    body: TemplateInput, group_id: str, actor: CurrentActor, session: Database, request: Request
):
    actor.require(group_id, Permission.APPROVAL_CONFIGURE, group_only=True)
    existing = latest_template(session, group_id, body.key)
    version = existing.version if existing else 0
    if body.expected_version != version:
        raise HTTPException(409, "This template changed. Reload it and try again")
    if body.key == ASSESSMENT_RESULTS and len(body.stages) < 2:
        raise HTTPException(
            422, "Assessment results require a marks verification stage and a result approval stage"
        )
    ids = {stage.role_id for stage in body.stages if stage.role_id}
    if ids:
        roles = session.scalars(select(Role).where(Role.group_id == group_id, Role.id.in_(ids))).all()
        if {role.id for role in roles if Permission.APPROVAL_DECIDE in role.permissions} != ids:
            raise HTTPException(422, "Every required role must have permission to decide approvals")
        if body.key == ATTENDANCE_CORRECTION and any(
            Permission.ATTENDANCE_READ not in role.permissions for role in roles
        ):
            raise HTTPException(422, "Attendance correction reviewers need permission to view attendance")
        if body.key in {ASSESSMENT_RESULTS, COURSE_COMPLETION} and any(
            Permission.ASSESSMENT_READ not in role.permissions for role in roles
        ):
            raise HTTPException(422, "Results reviewers need permission to view assessments and results")
        if body.key in {ACADEMIC_ROLLOVER, ROLLOVER_REVERSAL} and any(
            Permission.PROGRESSION_READ not in role.permissions for role in roles
        ):
            raise HTTPException(422, "Rollover reviewers need permission to view academic progression")
        if body.key == STUDENT_STANDING and any(
            Permission.STANDING_READ not in role.permissions for role in roles
        ):
            raise HTTPException(422, "Standing reviewers need permission to view student academic standing")
        if body.key == GRADUATION and any(
            Permission.GRADUATION_READ not in role.permissions for role in roles
        ):
            raise HTTPException(422, "Graduation reviewers need permission to view graduation records")
        if body.key == SECTION_PLACEMENT and any(
            Permission.SECTION_PLACEMENT_READ not in role.permissions for role in roles
        ):
            raise HTTPException(422, "Section placement reviewers need permission to view placement records")
        if body.key == ASSESSMENT_RESULTS:
            first_role = next((role for role in roles if role.id == body.stages[0].role_id), None)
            if first_role is not None and Permission.ASSESSMENT_VERIFY not in first_role.permissions:
                raise HTTPException(422, "The first stage role needs permission to verify assessment marks")
    row = Template(
        id=uid(),
        group_id=group_id,
        key=body.key,
        name=body.name,
        version=version + 1,
        stages=[stage.model_dump() for stage in body.stages],
    )
    session.add(row)
    actor.record(
        session,
        request,
        group_id,
        "approval.template_published",
        row.id,
        data={"key": row.key, "version": row.version},
    )
    commit(session)
    return show_template(row)


def inbox_query(group_id):
    return (
        select(Approval, Template, Institution.name)
        .join(Template, (Template.id == Approval.template_id) & (Template.group_id == Approval.group_id))
        .join(
            Institution,
            (Institution.id == Approval.institution_id) & (Institution.group_id == Approval.group_id),
        )
        .where(Approval.group_id == group_id)
    )


@router.get("", response_model=Page[ApprovalView])
def inbox(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    institution: str | None = None,
    status: Literal["pending", "approved", "rejected", "returned", "cancelled"] | None = None,
    q: Annotated[str, Query(max_length=160)] = "",
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
):
    institution = institution_scope(session, actor, group_id, Permission.APPROVAL_READ, institution)
    query = inbox_query(group_id).where(Approval.title.icontains(q, autoescape=True))
    if institution:
        query = query.where(Approval.institution_id == institution)
    if status:
        query = query.where(Approval.status == status)
    rows = session.execute(
        query.order_by(Approval.submitted_at.desc(), Approval.id).offset(offset).limit(26)
    ).all()
    return {"items": [show_request(*row) for row in rows[:25]], "has_more": len(rows) > 25}


@router.post("", status_code=201, response_model=ApprovalView)
def submit(body: RequestInput, group_id: str, actor: CurrentActor, session: Database, request: Request):
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, body.institution_id)
    if body.template_key == ADMISSIONS:
        raise HTTPException(422, "Submit admission reviews from the application record")
    if body.template_key == ATTENDANCE_CORRECTION:
        raise HTTPException(422, "Submit attendance corrections from the finalized attendance sheet")
    if body.template_key == ASSESSMENT_RESULTS:
        raise HTTPException(422, "Submit results from the internal assessment record")
    if body.template_key == COURSE_COMPLETION:
        raise HTTPException(422, "Submit course completion from the offering's course results")
    if body.template_key in {ACADEMIC_ROLLOVER, ROLLOVER_REVERSAL}:
        raise HTTPException(422, "Submit rollovers and reversals from academic progression")
    if body.template_key == STUDENT_STANDING:
        raise HTTPException(422, "Submit standing changes from the student record")
    if body.template_key == GRADUATION:
        raise HTTPException(422, "Submit graduation from the student's graduation record")
    if body.template_key == SECTION_PLACEMENT:
        raise HTTPException(422, "Submit section changes from the student's placement record")
    row, template = start_request(
        session, actor, group_id, body.institution_id, body.template_key, body.title
    )
    institution = session.get(Institution, body.institution_id)
    record_submission(session, request, actor, row, template)
    commit(session)
    return show_request(row, template, institution.name)


def read_request(session, actor, group_id, request_id):
    institution = institution_scope(session, actor, group_id, Permission.APPROVAL_READ)
    query = inbox_query(group_id).where(Approval.id == request_id)
    if institution:
        query = query.where(Approval.institution_id == institution)
    # Read the request version and its decisions from one database snapshot.
    rows = session.execute(
        query.add_columns(Decision)
        .outerjoin(Decision, (Decision.request_id == Approval.id) & (Decision.group_id == Approval.group_id))
        .order_by(Decision.stage)
    ).all()
    if not rows:
        raise HTTPException(404, "Approval request not found")
    approval, template, institution_name, _ = rows[0]
    history = [row[3] for row in rows if row[3] is not None]
    return approval, template, institution_name, history


def request_actions(session, actor, row, template, history):
    actions = permitted_actions(actor, row, template, {event.actor_id for event in history})
    if (
        template.key == ASSESSMENT_RESULTS
        and "approve" in actions
        and not can_review_results(session, actor, row)
    ):
        return []
    if (
        template.key == COURSE_COMPLETION
        and "approve" in actions
        and Permission.ASSESSMENT_READ not in actor.access.permissions
        and session.get(CourseResultBatch, row.id) is not None
    ):
        return []
    if (
        template.key in {ACADEMIC_ROLLOVER, ROLLOVER_REVERSAL}
        and "approve" in actions
        and not validate_reviewer_scope(session, actor, row)
    ):
        return []
    if (
        template.key == STUDENT_STANDING
        and "approve" in actions
        and Permission.STANDING_READ not in actor.access.permissions
        and session.get(StandingChange, row.id) is not None
    ):
        return []
    if (
        template.key == GRADUATION
        and "approve" in actions
        and Permission.GRADUATION_READ not in actor.access.permissions
    ):
        return []
    if (
        template.key == SECTION_PLACEMENT
        and "approve" in actions
        and Permission.SECTION_PLACEMENT_READ not in actor.access.permissions
    ):
        return []
    return actions


@router.get("/{request_id}", response_model=ApprovalDetail)
def detail(group_id: str, request_id: str, actor: CurrentActor, session: Database):
    row, template, institution_name, history = read_request(session, actor, group_id, request_id)
    application_id = None
    if template.key == ADMISSIONS and Permission.ADMISSIONS_READ in actor.access.permissions:
        application_id = session.scalar(
            select(Application.id).where(
                Application.group_id == group_id,
                Application.institution_id == row.institution_id,
                Application.approval_id == row.id,
            )
        )
    correction = None
    if template.key == ATTENDANCE_CORRECTION and Permission.ATTENDANCE_READ in actor.access.permissions:
        correction = find_correction(session, group_id, row.id)
    return show_request(row, template, institution_name) | {
        "application_id": application_id,
        "attendance_correction": correction,
        "assessment_review": review_context(session, actor, row)
        if template.key == ASSESSMENT_RESULTS
        else None,
        "course_review": course_review(session, actor, row) if template.key == COURSE_COMPLETION else None,
        "rollover_review": rollover_review(session, actor, row)
        if template.key in {ACADEMIC_ROLLOVER, ROLLOVER_REVERSAL}
        else None,
        "standing_review": standing_review(session, actor, row) if template.key == STUDENT_STANDING else None,
        "graduation_review": graduation_review(session, actor, row) if template.key == GRADUATION else None,
        "placement_review": placement_review(session, actor, row)
        if template.key == SECTION_PLACEMENT
        else None,
        "actions": request_actions(session, actor, row, template, history),
        "history": [
            {
                "actor_id": event.actor_id,
                "role": event.role,
                "action": event.action,
                "reason": event.reason,
                "stage": event.stage,
                "occurred_at": iso_utc(event.occurred_at),
            }
            for event in history
        ],
    }


@router.post("/{request_id}/decisions", status_code=204)
def decision(
    body: DecisionInput,
    group_id: str,
    request_id: str,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    row, template, _, history = read_request(session, actor, group_id, request_id)
    permission = Permission.APPROVAL_SUBMIT if body.action == "cancel" else Permission.APPROVAL_DECIDE
    institution_scope(session, actor, group_id, permission, row.institution_id)
    status = decide(
        session,
        actor,
        row,
        template,
        body,
        request_actions(session, actor, row, template, history),
    )
    if template.key == ADMISSIONS:
        sync_approval(session, request, actor, row, status)
    if template.key == ASSESSMENT_RESULTS:
        sync_result_review(session, request, actor, row, status)
    actor.record(
        session,
        request,
        group_id,
        f"approval.{body.action}",
        row.id,
        institution_id=row.institution_id,
        data={"stage": row.stage + 1, "status": status},
    )
    commit(session)


@router.get("/templates/decision-roles", response_model=list[Named])
def decision_roles(group_id: str, actor: CurrentActor, session: Database):
    actor.require(group_id, Permission.APPROVAL_CONFIGURE, group_only=True)
    return [
        {"id": role.id, "name": role.name}
        for role in session.scalars(select(Role).where(Role.group_id == group_id).order_by(Role.name))
        if Permission.APPROVAL_DECIDE in role.permissions
    ]

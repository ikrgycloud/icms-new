from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import exists, select

from backend.app.assessments.models import Assessment, AssessmentMark
from backend.app.assessments.reviews import submit_results
from backend.app.assessments.schemas import (
    AssessmentDetail,
    AssessmentEdit,
    AssessmentSetup,
    AssessmentView,
    MarksInput,
    MarksView,
    VersionInput,
)
from backend.app.assessments.service import (
    assessment_context,
    assessment_view,
    check_date,
    detail_view,
    mark_page,
    require_draft,
    save_marks,
    setup_values,
)
from backend.app.core.database import Database, commit, uid, utcnow
from backend.app.core.schemas import Page
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import institution_id
from backend.app.teaching.service import offering_context

router = APIRouter(prefix="/groups/{group_id}/assessments", tags=["Internal assessments"])
Offset = Annotated[int, Query(ge=0, le=100_000)]


def read_permission(actor, group_id):
    permissions = actor.tenant(group_id).permissions
    return (
        Permission.ASSESSMENT_READ
        if Permission.ASSESSMENT_READ in permissions
        else Permission.ASSESSMENT_RESULTS
    )


def record_change(session, request, actor, assessment, action, **data):
    actor.record(
        session,
        request,
        assessment.group_id,
        action,
        assessment.id,
        institution_id=assessment.institution_id,
        data={"version": assessment.version, **data},
    )


@router.get("/offerings/{offering_id}", response_model=Page[AssessmentView])
def assessments(
    group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    permission = read_permission(actor, group_id)
    offering_context(session, actor, group_id, offering_id, permission)
    query = select(Assessment).where(Assessment.offering_id == offering_id, Assessment.group_id == group_id)
    if permission == Permission.ASSESSMENT_RESULTS:
        query = query.where(Assessment.status == "published")
    rows = session.scalars(
        query.order_by(Assessment.assessment_date.desc(), Assessment.id).offset(offset).limit(26)
    ).all()
    return {"items": [assessment_view(row) for row in rows[:25]], "has_more": len(rows) > 25}


@router.post("/offerings/{offering_id}", response_model=AssessmentView, status_code=201)
def create_assessment(
    body: AssessmentSetup,
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    _, path = offering_context(
        session, actor, group_id, offering_id, Permission.ASSESSMENT_MANAGE, active=True, lock=True
    )
    check_date(session, path, body.assessment_date)
    assessment = Assessment(
        id=uid(),
        offering_id=offering_id,
        group_id=group_id,
        institution_id=institution_id(path),
        version=1,
        **setup_values(body),
    )
    session.add(assessment)
    record_change(session, request, actor, assessment, "assessment.created", offering_id=offering_id)
    result = assessment_view(assessment)
    commit(session)
    return result


@router.get("/{assessment_id}", response_model=AssessmentDetail)
def assessment_detail(group_id: str, assessment_id: RecordId, actor: CurrentActor, session: Database):
    assessment, offering, path, permission = read_assessment(session, actor, group_id, assessment_id)
    return detail_view(
        session, assessment, offering, path, include_review=permission == Permission.ASSESSMENT_READ
    )


def read_assessment(session, actor, group_id, assessment_id):
    permission = read_permission(actor, group_id)
    assessment, offering, path = assessment_context(session, actor, group_id, assessment_id, permission)
    if permission == Permission.ASSESSMENT_RESULTS and assessment.status != "published":
        raise HTTPException(404, "Assessment not found")
    return assessment, offering, path, permission


@router.patch("/{assessment_id}", response_model=AssessmentView)
def edit_assessment(
    body: AssessmentEdit,
    group_id: str,
    assessment_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    assessment, _, path = assessment_context(
        session, actor, group_id, assessment_id, Permission.ASSESSMENT_MANAGE, lock=True
    )
    require_draft(assessment, body.version)
    if session.scalar(
        select(
            exists().where(
                AssessmentMark.assessment_id == assessment.id, AssessmentMark.points > body.max_points
            )
        )
    ):
        raise HTTPException(422, "The assessment maximum cannot be below a saved mark")
    check_date(session, path, body.assessment_date)
    for field, value in setup_values(body).items():
        setattr(assessment, field, value)
    assessment.version += 1
    record_change(session, request, actor, assessment, "assessment.updated")
    result = assessment_view(assessment)
    commit(session)
    return result


@router.get("/{assessment_id}/marks", response_model=MarksView)
def marks(group_id: str, assessment_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    assessment, _, _, _ = read_assessment(session, actor, group_id, assessment_id)
    return mark_page(session, assessment, offset)


@router.patch("/{assessment_id}/marks", response_model=AssessmentView)
def update_marks(
    body: MarksInput,
    group_id: str,
    assessment_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    assessment, _, _ = assessment_context(
        session, actor, group_id, assessment_id, Permission.ASSESSMENT_MARK, lock=True
    )
    save_marks(session, assessment, body, actor.user.id)
    record_change(session, request, actor, assessment, "assessment.marks_saved", count=len(body.marks))
    result = assessment_view(assessment)
    commit(session)
    return result


@router.post("/{assessment_id}/submit", response_model=AssessmentDetail)
def submit_for_review(
    body: VersionInput,
    group_id: str,
    assessment_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    assessment, offering, path = assessment_context(
        session, actor, group_id, assessment_id, Permission.ASSESSMENT_MANAGE, lock=True
    )
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, assessment.institution_id)
    submit_results(session, request, actor, assessment, body.version)
    result = detail_view(session, assessment, offering, path)
    commit(session)
    return result


@router.post("/{assessment_id}/publish", response_model=AssessmentView)
def publish(
    body: VersionInput,
    group_id: str,
    assessment_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    assessment, _, _ = assessment_context(
        session, actor, group_id, assessment_id, Permission.ASSESSMENT_PUBLISH, lock=True
    )
    if assessment.status == "published" and body.version in {assessment.version, assessment.version - 1}:
        return assessment_view(assessment)
    if body.version != assessment.version:
        raise HTTPException(409, "This assessment changed. Reload it and try again")
    if assessment.status != "approved":
        raise HTTPException(409, "Complete marks verification and result approval before publishing")
    assessment.published_at = utcnow()
    assessment.status = "published"
    assessment.version += 1
    record_change(session, request, actor, assessment, "assessment.published")
    result = assessment_view(assessment)
    commit(session)
    return result

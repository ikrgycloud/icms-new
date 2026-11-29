from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from backend.app.assessments.course_models import CourseResult, CourseResultBatch
from backend.app.assessments.course_schemas import (
    CourseBatchView,
    CoursePolicy,
    CoursePreview,
    CoursePublished,
    CourseSubmit,
)
from backend.app.assessments.course_service import (
    batch_query,
    batch_view,
    course_snapshot,
    prepare_results,
    preview_token,
    result_totals,
    saved_results,
)
from backend.app.assessments.models import Assessment
from backend.app.assessments.schemas import AssessmentView, VersionInput
from backend.app.assessments.service import assessment_read_permission, assessment_view
from backend.app.core.database import Database, commit, utcnow
from backend.app.core.schemas import Page
from backend.app.governance.service import COURSE_COMPLETION, record_submission, start_request
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import institution_id
from backend.app.teaching.service import offering_context

router = APIRouter(prefix="/groups/{group_id}/course-results", tags=["Course results"])
Offset = Annotated[int, Query(ge=0, le=100_000)]


@router.get("/offerings/{offering_id}/components", response_model=Page[AssessmentView])
def components(
    group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    offering_context(session, actor, group_id, offering_id, Permission.ASSESSMENT_MANAGE)
    rows = session.scalars(
        select(Assessment)
        .where(
            Assessment.offering_id == offering_id,
            Assessment.group_id == group_id,
            Assessment.status == "published",
        )
        .order_by(Assessment.assessment_date, Assessment.id)
        .offset(offset)
        .limit(26)
    ).all()
    return {"items": [assessment_view(row) for row in rows[:25]], "has_more": len(rows) > 25}


@router.get("/offerings/{offering_id}", response_model=Page[CourseBatchView])
def batches(group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    permission = assessment_read_permission(actor, group_id)
    offering, _ = offering_context(session, actor, group_id, offering_id, permission)
    query = batch_query(group_id).where(CourseResultBatch.offering_id == offering_id)
    if permission == Permission.ASSESSMENT_RESULTS:
        query = query.where(CourseResultBatch.published_at.is_not(None))
    course = course_snapshot(session, offering)
    rows = session.execute(query.order_by(CourseResultBatch.revision.desc()).offset(offset).limit(26)).all()
    return {
        "items": [batch_view(batch, approval, course) for batch, approval in rows[:25]],
        "has_more": len(rows) > 25,
    }


@router.post("/offerings/{offering_id}/preview", response_model=CoursePreview)
def preview(
    body: CoursePolicy,
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    offset: Offset = 0,
):
    offering, path = offering_context(
        session, actor, group_id, offering_id, Permission.ASSESSMENT_MANAGE, active=True, lock=True
    )
    results = prepare_results(session, offering, group_id, path, body)
    return {
        "items": results[offset : offset + 25],
        "has_more": len(results) > offset + 25,
        "preview_token": preview_token(offering_id, body, results),
        "summary": result_totals(row.outcome for row in results),
    }


@router.post("/offerings/{offering_id}/submit", response_model=CourseBatchView, status_code=201)
def submit(
    body: CourseSubmit,
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    offering, path = offering_context(
        session, actor, group_id, offering_id, Permission.ASSESSMENT_MANAGE, lock=True, active=True
    )
    inst_id = institution_id(path)
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, inst_id)
    previous = session.execute(
        batch_query(group_id)
        .where(CourseResultBatch.offering_id == offering_id)
        .order_by(CourseResultBatch.revision.desc())
        .limit(1)
    ).first()
    if previous and (previous[0].published_at or previous[1].status in {"pending", "approved"}):
        raise HTTPException(409, "The offering already has a current course result batch")

    policy = CoursePolicy.model_validate(body.model_dump(exclude={"preview_token"}))
    results = prepare_results(session, offering, group_id, path, policy)
    if body.preview_token != preview_token(offering_id, policy, results):
        raise HTTPException(409, "The roster or rule changed. Refresh the preview before submitting")
    approval, template = start_request(
        session,
        actor,
        group_id,
        inst_id,
        COURSE_COMPLETION,
        f"Course completion · {offering.id[:8].upper()}",
    )
    batch = CourseResultBatch(
        id=approval.id,
        offering_id=offering_id,
        group_id=group_id,
        institution_id=inst_id,
        revision=previous[0].revision + 1 if previous else 1,
        policy=policy.model_dump(mode="json"),
        student_count=len(results),
    )
    session.add(batch)
    session.flush()
    session.add_all(
        [
            CourseResult(
                batch_id=batch.id,
                offering_id=offering_id,
                student_id=row.id,
                roster_position=position,
                percentage=row.percentage,
                outcome=row.outcome,
                credits=row.credits,
            )
            for position, row in enumerate(results, start=1)
        ]
    )
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        "course_results.submitted",
        batch.id,
        institution_id=inst_id,
        data={"offering_id": offering_id, "revision": batch.revision, "students": batch.student_count},
    )
    response = batch_view(batch, approval, course_snapshot(session, offering))
    commit(session)
    return response


def batch_context(session, actor, group_id, batch_id, permission, *, lock=False):
    actor.require(group_id, permission)
    record = session.execute(batch_query(group_id).where(CourseResultBatch.id == batch_id)).one_or_none()
    if record is None:
        raise HTTPException(404, "Course result batch not found")
    batch, approval = record
    offering, _ = offering_context(
        session, actor, group_id, batch.offering_id, permission, lock=lock, active=lock
    )
    if lock:
        session.refresh(batch)
        session.refresh(approval)
    if permission == Permission.ASSESSMENT_RESULTS and batch.published_at is None:
        raise HTTPException(404, "Course result batch not found")
    return batch, approval, offering


@router.get("/{batch_id}", response_model=CoursePublished)
def course_results(
    group_id: str, batch_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    permission = assessment_read_permission(actor, group_id)
    batch, approval, offering = batch_context(session, actor, group_id, batch_id, permission)
    ids = [part["assessment_id"] for part in batch.policy["components"]]
    titles = dict(
        session.execute(select(Assessment.id, Assessment.title).where(Assessment.id.in_(ids))).all()
    )
    return saved_results(session, batch, offset) | {
        "batch": batch_view(batch, approval, course_snapshot(session, offering)),
        "component_titles": titles,
    }


@router.post("/{batch_id}/publish", response_model=CourseBatchView)
def publish(
    body: VersionInput,
    group_id: str,
    batch_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    batch, approval, offering = batch_context(
        session, actor, group_id, batch_id, Permission.ASSESSMENT_PUBLISH, lock=True
    )
    if body.version != approval.version or approval.status != "approved":
        raise HTTPException(409, "Publish the current approved course results")
    if batch.published_at is None:
        batch.published_at = utcnow()
        actor.record(
            session,
            request,
            group_id,
            "course_results.published",
            batch.id,
            institution_id=batch.institution_id,
            data={"offering_id": offering.id, "revision": batch.revision, "students": batch.student_count},
        )
    result = batch_view(batch, approval, course_snapshot(session, offering))
    commit(session)
    return result

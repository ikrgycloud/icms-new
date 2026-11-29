from fastapi import HTTPException
from sqlalchemy import select

from backend.app.assessments.models import Assessment, AssessmentMarker, AssessmentReview
from backend.app.assessments.schemas import AssessmentReviewView
from backend.app.assessments.service import check_ready_for_review, require_draft
from backend.app.governance.service import ASSESSMENT_RESULTS, record_submission, start_request
from backend.app.identity.permissions import Permission
from backend.app.teaching.models import CurriculumCourse, Offering
from backend.app.teaching.service import lock_offering


def assessment_for_approval(session, approval):
    return session.execute(
        select(Assessment, AssessmentReview)
        .join(AssessmentReview, AssessmentReview.assessment_id == Assessment.id)
        .where(
            AssessmentReview.approval_id == approval.id,
            AssessmentReview.group_id == approval.group_id,
            AssessmentReview.institution_id == approval.institution_id,
        )
    ).one_or_none()


def review_context(session, actor, approval):
    if Permission.ASSESSMENT_READ not in actor.access.permissions:
        return None
    linked = assessment_for_approval(session, approval)
    if linked is None:
        return None
    assessment, review = linked
    offering = session.get(Offering, assessment.offering_id)
    course = session.get(CurriculumCourse, (offering.curriculum_id, offering.course_id))
    return AssessmentReviewView(
        assessment_id=assessment.id,
        title=assessment.title,
        course_code=course.code,
        course_name=course.name,
        submitted_version=review.submitted_version,
    )


def can_review_results(session, actor, approval):
    linked = assessment_for_approval(session, approval)
    if linked is None:
        # Requests created before this key was reserved retain their generic workflow.
        return True
    if Permission.ASSESSMENT_READ not in actor.access.permissions:
        return False
    if approval.stage == 0 and Permission.ASSESSMENT_VERIFY not in actor.access.permissions:
        return False
    assessment, _ = linked
    return session.get(AssessmentMarker, (assessment.id, actor.user.id)) is None


def submit_results(session, request, actor, assessment, version):
    require_draft(assessment, version)
    check_ready_for_review(session, assessment)
    approval, template = start_request(
        session,
        actor,
        assessment.group_id,
        assessment.institution_id,
        ASSESSMENT_RESULTS,
        f"Assessment results · {assessment.id[:8].upper()}",
    )
    if len(template.stages) < 2:
        raise HTTPException(409, "Configure a marks verification stage and a result approval stage")
    session.add(
        AssessmentReview(
            approval_id=approval.id,
            group_id=assessment.group_id,
            institution_id=assessment.institution_id,
            assessment_id=assessment.id,
            submitted_version=assessment.version,
        )
    )
    session.flush()
    assessment.status = "in_review"
    assessment.version += 1
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        assessment.group_id,
        "assessment.submitted",
        assessment.id,
        institution_id=assessment.institution_id,
        data={"approval_id": approval.id, "version": version},
    )


def sync_result_review(session, request, actor, approval, status):
    if status == "pending":
        return
    linked = assessment_for_approval(session, approval)
    if linked is None:
        return
    assessment, review = linked
    lock_offering(session, session.get(Offering, assessment.offering_id))
    session.refresh(assessment)
    if assessment.status != "in_review" or assessment.version != review.submitted_version + 1:
        raise HTTPException(409, "The assessment changed. Reload the review and try again")
    assessment.status = "approved" if status == "approved" else "draft"
    assessment.version += 1
    actor.record(
        session,
        request,
        assessment.group_id,
        "assessment.review_decided",
        assessment.id,
        institution_id=assessment.institution_id,
        data={"approval_id": approval.id, "status": status},
    )

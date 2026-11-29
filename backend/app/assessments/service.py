from collections import Counter
from decimal import ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import exists, select

from backend.app.academics.models import Semester
from backend.app.admissions.models import Application, Student
from backend.app.assessments.models import Assessment, AssessmentMark, AssessmentMarker, AssessmentReview
from backend.app.assessments.schemas import PERCENT, AssessmentDetail, AssessmentView, GradeBand, MarkView
from backend.app.core.database import insert_on_conflict, iso_utc, lock_versioned
from backend.app.directory.catalog import require_active
from backend.app.directory.models import Campus
from backend.app.governance.models import Approval, Template
from backend.app.identity.permissions import Permission
from backend.app.teaching.models import CurriculumCourse, Registration
from backend.app.teaching.scope import path_member
from backend.app.teaching.service import offering_context, registered_count


def assessment_read_permission(actor, group_id):
    permissions = actor.tenant(group_id).permissions
    return (
        Permission.ASSESSMENT_READ
        if Permission.ASSESSMENT_READ in permissions
        else Permission.ASSESSMENT_RESULTS
    )


def assessment_context(session, actor, group_id, assessment_id, permission: Permission, *, lock=False):
    actor.require(group_id, permission)
    assessment = session.scalar(
        select(Assessment).where(Assessment.id == assessment_id, Assessment.group_id == group_id)
    )
    if assessment is None:
        raise HTTPException(404, "Assessment not found")
    offering, path = offering_context(
        session, actor, group_id, assessment.offering_id, permission, lock=lock, active=lock
    )
    if lock:
        session.refresh(assessment)
    return assessment, offering, path


def check_date(session, path, scheduled_date):
    # Semester edits hold the same campus lock before checking assessment dates.
    lock_versioned(session, path_member(path, Campus))
    term = path_member(path, Semester)
    session.refresh(term)
    require_active(path)
    if not term.starts_on <= scheduled_date <= term.ends_on:
        raise HTTPException(422, "The assessment date must fall within the teaching semester")


def setup_values(body):
    return {
        "title": body.title,
        "assessment_date": body.assessment_date,
        "max_points": body.max_points,
        "grade_bands": [band.model_dump(mode="json") for band in body.grade_bands],
    }


def require_draft(assessment, version):
    if assessment.version != version:
        raise HTTPException(409, "This assessment changed. Reload it and try again")
    if assessment.status != "draft":
        raise HTTPException(409, "The assessment is locked for review or publication")


def assessment_view(row):
    return AssessmentView(
        id=row.id,
        offering_id=row.offering_id,
        title=row.title,
        assessment_date=row.assessment_date,
        max_points=row.max_points,
        grade_bands=row.grade_bands,
        roster_frozen=row.roster_frozen,
        status=row.status,
        version=row.version,
        published_at=iso_utc(row.published_at) if row.published_at else None,
    )


def detail_view(session, row, offering, path, *, include_review=True):
    course = session.get(CurriculumCourse, (offering.curriculum_id, offering.course_id))
    review = (
        session.execute(
            select(Approval, Template)
            .join(AssessmentReview, AssessmentReview.approval_id == Approval.id)
            .join(Template, (Template.id == Approval.template_id) & (Template.group_id == Approval.group_id))
            .where(AssessmentReview.assessment_id == row.id)
            .order_by(AssessmentReview.submitted_version.desc())
            .limit(1)
        ).first()
        if include_review
        else None
    )
    attempt = None
    if review is not None:
        approval, template = review
        attempt = {
            "id": approval.id,
            "status": approval.status,
            "stage": approval.stage + 1,
            "current_stage": template.stages[approval.stage]["label"],
            "submitted_at": iso_utc(approval.submitted_at),
        }
    return AssessmentDetail(
        **assessment_view(row).model_dump(),
        course_code=course.code,
        course_name=course.name,
        active=all(item.active for item in path),
        review=attempt,
    )


def grade_for(points, maximum, bands):
    return next(band for band in bands if points * 100 >= maximum * band.minimum_percent)


def roster_query(group_id, institution):
    return (
        select(Student.id, Student.registration_number, Application.applicant_name.label("name"))
        .select_from(Student)
        .join(
            Application,
            (Application.id == Student.application_id)
            & (Application.group_id == Student.group_id)
            & (Application.institution_id == Student.institution_id),
        )
        .where(Student.group_id == group_id, Student.institution_id == institution)
        .order_by(Student.registration_number, Student.id)
    )


def mark_page(session, assessment, offset):
    bands = [GradeBand.model_validate(band) for band in assessment.grade_bands]
    query = roster_query(assessment.group_id, assessment.institution_id)
    if assessment.roster_frozen:
        query = query.add_columns(AssessmentMark.status, AssessmentMark.points).join(
            AssessmentMark,
            (AssessmentMark.student_id == Student.id) & (AssessmentMark.assessment_id == assessment.id),
        )
    else:
        query = query.join(
            Registration,
            (Registration.student_id == Student.id) & (Registration.offering_id == assessment.offering_id),
        ).where(Registration.withdrawn_at.is_(None))
    rows = session.execute(query.offset(offset).limit(26)).mappings().all()
    items = []
    for row in rows[:25]:
        data = dict(row)
        points = data.get("points")
        grade = grade_for(points, assessment.max_points, bands) if points is not None else None
        percent = (
            (points * 100 / assessment.max_points).quantize(PERCENT, rounding=ROUND_HALF_UP)
            if grade
            else None
        )
        items.append(
            MarkView(
                id=data["id"],
                name=data["name"],
                registration_number=data["registration_number"],
                status=data.get("status", "unmarked"),
                points=points,
                percentage=percent,
                grade=grade.label if grade else None,
                passing=grade.passing if grade else None,
            )
        )
    return {
        "items": items,
        "has_more": len(rows) > 25,
        "version": assessment.version,
        "summary": marks_summary(session, assessment, bands),
    }


def marks_summary(session, assessment, bands):
    if not assessment.roster_frozen:
        total = session.scalar(registered_count(assessment.offering_id))
        return {"students": total, "unmarked": total, "absent": 0, "passed": 0, "failed": 0}
    rows = session.execute(
        select(AssessmentMark.status, AssessmentMark.points).where(
            AssessmentMark.assessment_id == assessment.id
        )
    ).all()
    counts = Counter(
        ("passed" if grade_for(points, assessment.max_points, bands).passing else "failed")
        if status == "scored"
        else status
        for status, points in rows
    )
    return {"students": len(rows), **{key: counts[key] for key in ("unmarked", "absent", "passed", "failed")}}


def save_marks(session, assessment, body, user_id):
    require_draft(assessment, body.version)
    if any(mark.points is not None and mark.points > assessment.max_points for mark in body.marks):
        raise HTTPException(422, "Points cannot exceed the assessment maximum")
    proposed = {mark.student_id: mark for mark in body.marks}

    if assessment.roster_frozen:
        rows = session.scalars(
            select(AssessmentMark).where(
                AssessmentMark.assessment_id == assessment.id,
                AssessmentMark.student_id.in_(proposed),
            )
        )
        marks = {row.student_id: row for row in rows}
    else:
        active_ids = session.scalars(
            select(Registration.student_id).where(
                Registration.offering_id == assessment.offering_id, Registration.withdrawn_at.is_(None)
            )
        )
        marks = {
            student_id: AssessmentMark(
                assessment_id=assessment.id,
                offering_id=assessment.offering_id,
                student_id=student_id,
                status="unmarked",
            )
            for student_id in active_ids
        }

    if not proposed.keys() <= marks.keys():
        raise HTTPException(409, "The assessment roster changed. Reload to see eligible students")
    for student_id, value in proposed.items():
        mark = marks[student_id]
        mark.status = value.status
        mark.points = value.points
    if not assessment.roster_frozen:
        session.add_all(marks.values())
        session.flush()
        assessment.roster_frozen = True

    assessment.version += 1
    session.execute(
        insert_on_conflict(session, AssessmentMarker)
        .values(assessment_id=assessment.id, user_id=user_id)
        .on_conflict_do_nothing(index_elements=[AssessmentMarker.assessment_id, AssessmentMarker.user_id])
    )


def check_ready_for_review(session, row):
    if not row.roster_frozen or not session.scalar(
        select(exists().where(AssessmentMark.assessment_id == row.id))
    ):
        raise HTTPException(409, "Record marks for the course roster before submitting")
    if session.scalar(
        select(exists().where(AssessmentMark.assessment_id == row.id, AssessmentMark.status == "unmarked"))
    ):
        raise HTTPException(409, "Score or mark absent every student before submitting")

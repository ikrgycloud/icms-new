import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction

from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.admissions.models import Student
from backend.app.assessments.course_models import CourseResult, CourseResultBatch
from backend.app.assessments.course_schemas import CourseBatchView, CoursePolicy, CourseReviewView, ResultRow
from backend.app.assessments.models import Assessment, AssessmentMark
from backend.app.assessments.service import roster_query
from backend.app.core.database import iso_utc
from backend.app.governance.models import Approval
from backend.app.identity.permissions import Permission
from backend.app.teaching.models import CurriculumCourse, Offering, Registration
from backend.app.teaching.scope import institution_id


def course_snapshot(session, offering):
    return session.get(CurriculumCourse, (offering.curriculum_id, offering.course_id))


def batch_query(group_id):
    return (
        select(CourseResultBatch, Approval)
        .join(
            Approval,
            (Approval.id == CourseResultBatch.id) & (Approval.group_id == CourseResultBatch.group_id),
        )
        .where(CourseResultBatch.group_id == group_id)
    )


def batch_view(batch, approval, course):
    return CourseBatchView(
        id=batch.id,
        offering_id=batch.offering_id,
        revision=batch.revision,
        status="published" if batch.published_at else approval.status,
        published_at=iso_utc(batch.published_at) if batch.published_at else None,
        approval_version=approval.version,
        course_code=course.code,
        course_name=course.name,
        policy=CoursePolicy.model_validate(batch.policy),
    )


def course_review(session, actor, approval):
    if Permission.ASSESSMENT_READ not in actor.access.permissions:
        return None
    batch = session.get(CourseResultBatch, approval.id)
    if (
        batch is None
        or batch.group_id != approval.group_id
        or batch.institution_id != approval.institution_id
    ):
        return None
    course = course_snapshot(session, session.get(Offering, batch.offering_id))
    return CourseReviewView(
        batch_id=batch.id,
        offering_id=batch.offering_id,
        course_code=course.code,
        course_name=course.name,
        roster_count=batch.student_count,
    )


def display_percentage(value):
    return Decimal((200 * value.numerator + value.denominator) // (2 * value.denominator)).scaleb(-2)


def prepare_results(session, offering, group_id, path, policy):
    weights = {part.assessment_id: Fraction(part.weight) for part in policy.components}
    selected = session.scalars(
        select(Assessment).where(
            Assessment.id.in_(weights),
            Assessment.offering_id == offering.id,
            Assessment.group_id == group_id,
            Assessment.status == "published",
        )
    ).all()
    if len(selected) != len(weights):
        raise HTTPException(422, "Use published assessments from this course offering")
    scales = {row.id: weights[row.id] / Fraction(row.max_points) for row in selected}
    roster = (
        session.execute(
            roster_query(group_id, institution_id(path))
            .join(
                Registration,
                (Registration.student_id == Student.id) & (Registration.offering_id == offering.id),
            )
            .where(Registration.withdrawn_at.is_(None))
        )
        .mappings()
        .all()
    )
    if not roster:
        raise HTTPException(409, "Register students before preparing course results")

    points = defaultdict(Fraction)
    complete = Counter()
    marks = session.execute(
        select(
            AssessmentMark.assessment_id,
            AssessmentMark.student_id,
            AssessmentMark.status,
            AssessmentMark.points,
        )
        .join(
            Registration,
            (Registration.offering_id == AssessmentMark.offering_id)
            & (Registration.student_id == AssessmentMark.student_id),
        )
        .where(AssessmentMark.assessment_id.in_(weights), Registration.withdrawn_at.is_(None))
        .execution_options(yield_per=1000)
    )
    for assessment_id, student_id, status, score in marks:
        if status == "scored":
            points[student_id] += Fraction(score) * scales[assessment_id]
            complete[student_id] += 1
        elif status == "absent" and policy.absence_as_zero:
            complete[student_id] += 1

    threshold = Fraction(policy.pass_percent)
    credits = course_snapshot(session, offering).credits
    results = []
    for student in roster:
        student_id = student["id"]
        if complete[student_id] != len(weights):
            outcome, grade = "incomplete", None
        else:
            score = points[student_id]
            outcome, grade = ("passed" if score >= threshold else "failed"), display_percentage(score)
        results.append(
            ResultRow(
                **dict(student),
                percentage=grade,
                outcome=outcome,
                credits=credits if outcome == "passed" else Decimal("0.00"),
            )
        )
    return results


def preview_token(offering_id, policy, results):
    payload = {
        "offering_id": offering_id,
        "policy": policy.model_dump(mode="json"),
        "results": [
            (row.id, str(row.percentage), row.outcome, str(row.credits))
            for row in sorted(results, key=lambda row: row.id)
        ],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def result_totals(outcomes):
    counts = Counter(outcomes)
    return {"students": counts.total(), **{key: counts[key] for key in ("passed", "failed", "incomplete")}}


def saved_results(session, batch, offset):
    rows = (
        session.execute(
            roster_query(batch.group_id, batch.institution_id)
            .add_columns(CourseResult.percentage, CourseResult.outcome, CourseResult.credits)
            .join(CourseResult, (CourseResult.student_id == Student.id) & (CourseResult.batch_id == batch.id))
            .order_by(None)
            .order_by(CourseResult.roster_position)
            .offset(offset)
            .limit(26)
        )
        .mappings()
        .all()
    )
    counts = dict(
        session.execute(
            select(CourseResult.outcome, func.count())
            .where(CourseResult.batch_id == batch.id)
            .group_by(CourseResult.outcome)
        ).all()
    )
    return {
        "items": rows[:25],
        "has_more": len(rows) > 25,
        "summary": {
            "students": batch.student_count,
            **{key: counts.get(key, 0) for key in ("passed", "failed", "incomplete")},
        },
    }

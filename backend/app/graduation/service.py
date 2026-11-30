from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import or_, select

from backend.app.academics.models import Regulation, Semester
from backend.app.admissions.models import Student
from backend.app.core.database import iso_utc
from backend.app.directory.catalog import Kind
from backend.app.governance.models import Approval
from backend.app.graduation.models import Graduation
from backend.app.graduation.schemas import (
    CreditEvidence,
    ElectiveCompletion,
    Eligibility,
    GraduationReview,
    GraduationView,
)
from backend.app.identity.permissions import Permission
from backend.app.progression.placement import effective_section_id
from backend.app.standing.service import active_request as active_standing_request
from backend.app.standing.state import standing_version
from backend.app.students.history import course_attempts
from backend.app.teaching.electives import baskets_for_curricula
from backend.app.teaching.equivalencies import equivalencies_for_curricula
from backend.app.teaching.models import CurriculumCourse
from backend.app.teaching.scope import authorized_path, path_member


def current_path(session, actor, student, permission, *, active=False):
    section_id = session.scalar(
        select(effective_section_id())
        .select_from(Student)
        .where(Student.id == student.id, Student.group_id == student.group_id)
    )
    if section_id is None:
        return None
    return authorized_path(
        session, actor, student.group_id, Kind.SECTION, section_id, permission, active=active
    )


def curriculum_courses(session, curriculum_id):
    return session.scalars(
        select(CurriculumCourse)
        .where(CurriculumCourse.curriculum_id == curriculum_id)
        .order_by(CurriculumCourse.code, CurriculumCourse.course_id)
    ).all()


def elective_completion(baskets, completed_course_ids):
    return [
        ElectiveCompletion(
            id=basket.id,
            name=basket.name,
            minimum_passes=basket.minimum_passes,
            published_passes=len(completed_course_ids.intersection(basket.course_ids)),
        )
        for basket in baskets
    ]


def graduation_eligibility(session, student, path, policy, *, as_of: date | None = None):
    current, _ = standing_version(session, student.id)
    curriculum = curriculum_courses(session, policy.curriculum_id)
    snapshots = {item.course_id: item for item in curriculum}
    equivalents = equivalencies_for_curricula(session, [policy.curriculum_id]).get(policy.curriculum_id, [])
    replacements = {rule.source_course_id: rule for rule in equivalents}
    attempts = course_attempts(student).subquery()
    query = (
        select(attempts.c.course_id, attempts.c.earned_credits, attempts.c.result_batch_id)
        .where(
            or_(
                attempts.c.course_id.in_(snapshots)
                & (attempts.c.regulation_id == path_member(path, Regulation).id),
                attempts.c.course_id.in_(replacements),
            ),
            attempts.c.outcome == "passed",
            attempts.c.term_end <= path_member(path, Semester).ends_on,
        )
        .order_by(attempts.c.earned_credits.desc(), attempts.c.published_at, attempts.c.offering_id)
    )
    if as_of is not None:
        cutoff = datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=UTC)
        query = query.where(attempts.c.published_at < cutoff)
    best = {}
    for original_course_id, earned, result_batch in session.execute(query):
        rule = replacements.get(original_course_id)
        item = snapshots[rule.target_course_id if rule else original_course_id]
        credited = min(earned, item.credits) if rule else earned
        previous = best.get(item.course_id)
        if previous and (previous.earned_credits, previous.equivalent_course_id is None) >= (
            credited,
            rule is None,
        ):
            continue
        best[item.course_id] = CreditEvidence(
            course_id=item.course_id,
            code=item.code,
            name=item.name,
            earned_credits=credited,
            result_batch_id=result_batch,
            equivalent_course_id=rule.source_course_id if rule else None,
            equivalent_course_code=rule.source_code if rule else None,
        )
    completed = [best[item.course_id] for item in curriculum if item.course_id in best]
    credits = sum((course.earned_credits for course in completed), start=Decimal("0.00"))
    missing = [item.code for item in curriculum if item.required and item.course_id not in best]
    basket_map = baskets_for_curricula(session, [policy.curriculum_id])
    electives = elective_completion(basket_map.get(policy.curriculum_id, []), set(best))
    reasons = []
    if current != "active":
        reasons.append(f"Academic standing is {current}")
    if active_standing_request(session, student):
        reasons.append("A standing change awaits review or application")
    if credits < policy.minimum_credits:
        reasons.append("Published credits are below the graduation minimum")
    if missing:
        reasons.append("Required curriculum courses remain incomplete")
    reasons.extend(
        f"{item.name} requires {item.minimum_passes} published passes"
        for item in electives
        if item.published_passes < item.minimum_passes
    )
    return Eligibility(
        eligible=not reasons,
        standing=current,
        earned_credits=credits,
        missing_required_codes=missing,
        reasons=reasons,
        courses=completed,
        elective_baskets=electives,
    )


def requests_for(student):
    return (
        select(Graduation, Approval)
        .join(
            Approval,
            (Approval.id == Graduation.id)
            & (Approval.group_id == Graduation.group_id)
            & (Approval.institution_id == Graduation.institution_id),
        )
        .where(
            Graduation.student_id == student.id,
            Graduation.group_id == student.group_id,
            Graduation.institution_id == student.institution_id,
        )
    )


def awaiting_graduation(session, student):
    query = (
        requests_for(student)
        .with_only_columns(Graduation.id)
        .where(
            Graduation.awarded_at.is_(None),
            Approval.status.in_(("pending", "approved")),
        )
    )
    return session.scalar(query.limit(1)) is not None


def graduation_view(record, approval, baskets):
    return GraduationView(
        id=record.id,
        credential=record.credential,
        curriculum_id=record.curriculum_id,
        award_date=record.award_date,
        earned_credits=record.earned_credits,
        minimum_credits=record.minimum_credits,
        policy_version=record.policy_version,
        courses=record.courses,
        elective_baskets=elective_completion(baskets, {course["course_id"] for course in record.courses}),
        status="awarded" if record.awarded_at else approval.status,
        version=approval.version,
        submitted_at=iso_utc(approval.submitted_at),
        awarded_at=iso_utc(record.awarded_at) if record.awarded_at else None,
    )


def graduation_review(session, actor, approval):
    if Permission.GRADUATION_READ not in actor.access.permissions:
        return None
    record = session.scalar(
        select(Graduation).where(
            Graduation.id == approval.id,
            Graduation.group_id == approval.group_id,
            Graduation.institution_id == approval.institution_id,
        )
    )
    if record is None:
        return None
    student = session.get(Student, record.student_id)
    return GraduationReview(
        student_id=record.student_id,
        registration_number=student.registration_number,
        credential=record.credential,
        award_date=record.award_date,
        earned_credits=record.earned_credits,
        minimum_credits=record.minimum_credits,
    )

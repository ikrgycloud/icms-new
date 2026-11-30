from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from backend.app.academics.models import Regulation
from backend.app.admissions.service import scoped_student
from backend.app.core.database import Database, commit, iso_utc, lock_versioned, utcnow
from backend.app.core.schemas import Named
from backend.app.governance.models import Approval
from backend.app.governance.service import GRADUATION, record_submission, start_request
from backend.app.graduation.models import Graduation, GraduationPolicy
from backend.app.graduation.schemas import (
    GraduationInput,
    GraduationView,
    PolicyInput,
    PolicyView,
    StudentGraduation,
)
from backend.app.graduation.service import (
    awaiting_graduation,
    current_path,
    curriculum_courses,
    graduation_eligibility,
    graduation_view,
    requests_for,
)
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.progression.schemas import DecisionVersion
from backend.app.standing.service import active_request as active_standing_request
from backend.app.standing.state import standing_version
from backend.app.teaching.electives import baskets_for_curricula
from backend.app.teaching.models import Curriculum
from backend.app.teaching.schemas import RecordId
from backend.app.teaching.scope import path_member

router = APIRouter(prefix="/groups/{group_id}/students/{student_id}/graduation", tags=["Graduation"])
Offset = Annotated[int, Query(ge=0, le=100_000)]


def graduation_regulation(session, actor, student, permission, *, active=False):
    path = current_path(session, actor, student, permission, active=active)
    if path is None:
        raise HTTPException(409, "Assign the student to a section to use a graduation policy")
    return path, path_member(path, Regulation)


@router.get("", response_model=StudentGraduation)
def show_graduation(
    group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    permission = Permission.GRADUATION_READ
    student, application = scoped_student(session, actor, group_id, student_id, permission)
    path = current_path(session, actor, student, permission)
    regulation = path_member(path, Regulation) if path else None
    applied_policy = session.get(GraduationPolicy, regulation.id) if regulation else None
    records = session.execute(
        requests_for(student).order_by(Approval.submitted_at.desc(), Graduation.id).offset(offset).limit(26)
    ).all()
    versions = {row[0].curriculum_id for row in records[:25]}
    baskets = baskets_for_curricula(session, versions) if versions else {}
    return StudentGraduation(
        name=application.applicant_name,
        registration_number=student.registration_number,
        regulation=Named(id=regulation.id, name=regulation.name) if regulation else None,
        policy=PolicyView.model_validate(applied_policy) if applied_policy else None,
        eligibility=graduation_eligibility(session, student, path, applied_policy)
        if applied_policy
        else None,
        active_request=awaiting_graduation(session, student),
        items=[graduation_view(*row, baskets.get(row[0].curriculum_id, [])) for row in records[:25]],
        has_more=len(records) > 25,
    )


@router.get("/curricula", response_model=list[Named])
def eligible_curricula(group_id: str, student_id: RecordId, actor: CurrentActor, session: Database):
    permission = Permission.GRADUATION_READ
    student, _ = scoped_student(session, actor, group_id, student_id, permission)
    _, regulation = graduation_regulation(session, actor, student, permission)
    choices = session.scalars(
        select(Curriculum)
        .where(Curriculum.regulation_id == regulation.id)
        .order_by(Curriculum.version.desc())
    )
    return [Named(id=choice.id, name=f"{choice.title} · Version {choice.version}") for choice in choices]


@router.put("/policy", response_model=PolicyView)
def save_policy(
    body: PolicyInput,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    permission = Permission.GRADUATION_CONFIGURE
    student, _ = scoped_student(session, actor, group_id, student_id, permission, lock=True)
    _, regulation = graduation_regulation(session, actor, student, permission, active=True)
    lock_versioned(session, regulation)
    policy = session.get(GraduationPolicy, regulation.id)
    if (policy.version if policy else 0) != body.version:
        raise HTTPException(409, "Reload the current graduation policy")
    curriculum = session.get(Curriculum, body.curriculum_id)
    if curriculum is None or curriculum.regulation_id != regulation.id:
        raise HTTPException(422, "Choose a published curriculum for this regulation")
    if body.minimum_credits > sum(course.credits for course in curriculum_courses(session, curriculum.id)):
        raise HTTPException(422, "Minimum credits exceed the chosen curriculum's credit total")
    if policy is None:
        policy = GraduationPolicy(
            regulation_id=regulation.id, institution_id=student.institution_id, group_id=group_id, version=0
        )
        session.add(policy)
    for field, value in body.model_dump(exclude={"version"}).items():
        setattr(policy, field, value)
    policy.version += 1
    actor.record(
        session,
        request,
        group_id,
        "graduation.policy_saved",
        regulation.id,
        institution_id=student.institution_id,
        data={"curriculum_id": policy.curriculum_id, "version": policy.version},
    )
    result = PolicyView.model_validate(policy)
    commit(session)
    return result


@router.post("/requests", response_model=GraduationView, status_code=201)
def request_graduation(
    body: GraduationInput,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    permission = Permission.GRADUATION_SUBMIT
    student, _ = scoped_student(session, actor, group_id, student_id, permission, lock=True)
    institution_scope(session, actor, group_id, Permission.APPROVAL_SUBMIT, student.institution_id)
    path, regulation = graduation_regulation(session, actor, student, permission, active=True)
    policy = session.get(GraduationPolicy, regulation.id)
    if policy is None or policy.version != body.policy_version:
        raise HTTPException(409, "Reload the graduation policy before requesting an award")
    enrolled_on = date.fromisoformat(iso_utc(student.enrolled_at)[:10])
    if not enrolled_on <= body.award_date <= utcnow().date():
        raise HTTPException(422, "Use an award date between enrollment and today")
    if awaiting_graduation(session, student):
        raise HTTPException(409, "A graduation request for this student is already active")
    evidence = graduation_eligibility(session, student, path, policy, as_of=body.award_date)
    if not evidence.eligible:
        raise HTTPException(409, "Graduation criteria are unmet on the proposed award date")
    approval, template = start_request(
        session,
        actor,
        group_id,
        student.institution_id,
        GRADUATION,
        f"Graduation review · {student.id[:8].upper()}",
    )
    record = Graduation(
        id=approval.id,
        student_id=student.id,
        group_id=group_id,
        institution_id=student.institution_id,
        source_section_id=path[0].id,
        curriculum_id=policy.curriculum_id,
        credential=policy.credential,
        minimum_credits=policy.minimum_credits,
        policy_version=policy.version,
        earned_credits=evidence.earned_credits,
        courses=[course.model_dump(mode="json", exclude_none=True) for course in evidence.courses],
        award_date=body.award_date,
    )
    session.add(record)
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        "graduation.requested",
        student.id,
        institution_id=student.institution_id,
        data={"approval_id": approval.id, "policy_version": policy.version},
    )
    baskets = baskets_for_curricula(session, [record.curriculum_id])
    result = graduation_view(record, approval, baskets.get(record.curriculum_id, []))
    commit(session)
    return result


@router.post("/requests/{request_id}/award", response_model=GraduationView)
def award_graduation(
    body: DecisionVersion,
    group_id: str,
    student_id: RecordId,
    request_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    permission = Permission.GRADUATION_AWARD
    student, _ = scoped_student(session, actor, group_id, student_id, permission, lock=True)
    row = session.execute(requests_for(student).where(Graduation.id == request_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "Graduation request not found")
    record, approval = row
    if approval.status != "approved" or approval.version != body.version:
        raise HTTPException(409, "Use the current approved graduation request")
    if record.awarded_at is None:
        path, _ = graduation_regulation(session, actor, student, permission, active=True)
        if path[0].id != record.source_section_id:
            raise HTTPException(409, "Student placement changed after review")
        if standing_version(session, student.id)[0] != "active" or active_standing_request(session, student):
            raise HTTPException(409, "Resolve the student's academic standing before awarding graduation")
        record.awarded_at = utcnow()
        actor.record(
            session,
            request,
            group_id,
            "graduation.awarded",
            student.id,
            institution_id=student.institution_id,
            data={"approval_id": approval.id},
        )
    baskets = baskets_for_curricula(session, [record.curriculum_id])
    result = graduation_view(record, approval, baskets.get(record.curriculum_id, []))
    commit(session)
    return result

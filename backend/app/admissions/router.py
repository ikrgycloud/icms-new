from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import aliased

from backend.app.academics.models import Section
from backend.app.academics.placement import active_section_choices, section_for_enrollment
from backend.app.admissions.models import Application, Student
from backend.app.admissions.schemas import ApplicationView, StudentView
from backend.app.admissions.service import application_item, change_application, student_item
from backend.app.core.database import Database, commit, uid
from backend.app.core.schemas import Named, Page
from backend.app.directory.models import Institution
from backend.app.governance.service import ADMISSIONS, record_submission, start_request
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.progression.placement import effective_section_id
from backend.app.standing.schemas import Standing
from backend.app.standing.state import current_standing

router = APIRouter(prefix="/groups/{group_id}", tags=["Admissions and enrollment"])
ApplicationStatus = Literal[
    "draft", "in_review", "approved", "rejected", "offered", "accepted", "enrolled", "withdrawn"
]
TRANSITIONS = {
    "submit": ({"draft"}, "in_review"),
    "offer": ({"approved"}, "offered"),
    "accept": ({"offered"}, "accepted"),
    "withdraw": ({"draft", "approved", "offered", "accepted"}, "withdrawn"),
}
Search = Annotated[str, Query(max_length=160)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


class ApplicantInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    applicant_name: str = Field(min_length=1, max_length=160)
    email: EmailStr = Field(max_length=200)
    intake: str = Field(min_length=1, max_length=40)


class ApplicationInput(ApplicantInput):
    institution_id: str = Field(min_length=36, max_length=36)


class ApplicantEdit(ApplicantInput):
    version: int = Field(ge=1)


class Transition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["submit", "offer", "accept", "withdraw"]
    version: int = Field(ge=1)


class Enrollment(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    registration_number: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9/-]+$")
    version: int = Field(ge=1)
    initial_section_id: str | None = Field(default=None, min_length=36, max_length=36)


def applications_query(group_id: str):
    return (
        select(Application, Institution.name)
        .join(
            Institution,
            (Institution.id == Application.institution_id) & (Institution.group_id == Application.group_id),
        )
        .where(Application.group_id == group_id)
    )


def get_application(session, actor, group_id, application_id, permission):
    institution = institution_scope(session, actor, group_id, permission)
    query = applications_query(group_id).where(Application.id == application_id)
    if institution:
        query = query.where(Application.institution_id == institution)
    result = session.execute(query).first()
    if not result:
        raise HTTPException(404, "Application not found")
    return result


def check_transition(session, actor, group_id, row, version):
    institution_scope(session, actor, group_id, Permission.ADMISSIONS_WRITE, row.institution_id)
    if row.version != version:
        raise HTTPException(409, "This application changed. Reload it and try again")


@router.get("/admissions", response_model=Page[ApplicationView])
def list_applications(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    institution: str | None = None,
    status: ApplicationStatus | None = None,
    q: Search = "",
    offset: Offset = 0,
):
    institution = institution_scope(session, actor, group_id, Permission.ADMISSIONS_READ, institution)
    query = applications_query(group_id).where(Application.applicant_name.icontains(q, autoescape=True))
    if institution:
        query = query.where(Application.institution_id == institution)
    if status:
        query = query.where(Application.status == status)
    rows = session.execute(
        query.order_by(Application.created_at.desc(), Application.id).offset(offset).limit(26)
    ).all()
    return {"items": [application_item(*row) for row in rows[:25]], "has_more": len(rows) > 25}


@router.get("/admissions/section-choices", response_model=list[Named])
def section_choices(group_id: str, institution: str, actor: CurrentActor, session: Database, q: Search = ""):
    institution_scope(session, actor, group_id, Permission.ADMISSIONS_WRITE, institution)
    return active_section_choices(session, group_id, institution, q)


@router.get("/admissions/{application_id}", response_model=ApplicationView)
def application(group_id: str, application_id: str, actor: CurrentActor, session: Database):
    return application_item(
        *get_application(session, actor, group_id, application_id, Permission.ADMISSIONS_READ)
    )


@router.post("/admissions", status_code=201, response_model=ApplicationView)
def create_application(
    body: ApplicationInput, group_id: str, actor: CurrentActor, session: Database, request: Request
):
    institution_scope(session, actor, group_id, Permission.ADMISSIONS_WRITE, body.institution_id)
    row = Application(id=uid(), group_id=group_id, created_by=actor.user.id, **body.model_dump())
    session.add(row)
    institution = session.get(Institution, body.institution_id)
    actor.record(session, request, group_id, "admissions.created", row.id, institution_id=row.institution_id)
    commit(session)
    return application_item(row, institution.name)


@router.patch("/admissions/{application_id}", status_code=204)
def edit_application(
    body: ApplicantEdit,
    group_id: str,
    application_id: str,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    row, _ = get_application(session, actor, group_id, application_id, Permission.ADMISSIONS_WRITE)
    check_transition(session, actor, group_id, row, body.version)
    if row.status != "draft":
        raise HTTPException(409, "Only a draft application can be edited")
    updates = body.model_dump(exclude={"version"})
    change_application(session, row, body.version, **updates)
    actor.record(
        session,
        request,
        group_id,
        "admissions.updated",
        row.id,
        institution_id=row.institution_id,
        data={"fields": sorted(updates)},
    )
    commit(session)


@router.post("/admissions/{application_id}/transitions", status_code=204)
def transition_application(
    body: Transition,
    group_id: str,
    application_id: str,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    row, _ = get_application(session, actor, group_id, application_id, Permission.ADMISSIONS_WRITE)
    check_transition(session, actor, group_id, row, body.version)
    origins, target = TRANSITIONS[body.action]
    if row.status not in origins:
        raise HTTPException(409, "This action is unavailable at the current application stage")
    values = {"status": target}
    approval = None
    if target == "in_review":
        actor.require(group_id, Permission.APPROVAL_SUBMIT)
        # Keep applicant PII out of shared approval titles.
        approval, template = start_request(
            session,
            actor,
            group_id,
            row.institution_id,
            ADMISSIONS,
            f"Admission review · {row.id[:8].upper()}",
        )
        values["approval_id"] = approval.id
    change_application(session, row, body.version, **values)
    if approval:
        record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        f"admissions.{body.action}",
        row.id,
        institution_id=row.institution_id,
        data={"status": target},
    )
    commit(session)


@router.post("/admissions/{application_id}/enrollment", response_model=StudentView)
def enroll(
    body: Enrollment,
    group_id: str,
    application_id: str,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    row, institution_name = get_application(
        session, actor, group_id, application_id, Permission.ADMISSIONS_WRITE
    )
    registration = body.registration_number.upper()
    if row.status == "enrolled":
        current = aliased(Section)
        existing = session.execute(
            select(Student, Section.name, current.id, current.name, current_standing())
            .outerjoin(Section, Section.id == Student.initial_section_id)
            .outerjoin(current, current.id == effective_section_id())
            .where(
                Student.group_id == group_id,
                Student.institution_id == row.institution_id,
                Student.application_id == row.id,
            )
        ).first()
        if (
            existing
            and existing[0].registration_number == registration
            and existing[0].initial_section_id == body.initial_section_id
        ):
            return student_item(existing[0], row, institution_name, *existing[1:])
        raise HTTPException(409, "This applicant already has an enrollment")
    check_transition(session, actor, group_id, row, body.version)
    if row.status != "accepted":
        raise HTTPException(409, "Record acceptance of the offer before enrolling the applicant")
    section = section_for_enrollment(session, group_id, row.institution_id, body.initial_section_id)
    change_application(session, row, body.version, status="enrolled")
    student = Student(
        id=uid(),
        group_id=group_id,
        institution_id=row.institution_id,
        application_id=row.id,
        registration_number=registration,
        initial_section_id=body.initial_section_id,
    )
    session.add(student)
    actor.record(
        session,
        request,
        group_id,
        "student.enrolled",
        student.id,
        institution_id=row.institution_id,
        data={"application_id": row.id, "initial_section_id": body.initial_section_id},
    )
    commit(session)
    return student_item(student, row, institution_name, section.name if section else None)


@router.get("/students", response_model=Page[StudentView])
def students(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    institution: str | None = None,
    standing: Standing | None = None,
    q: Search = "",
    offset: Offset = 0,
):
    institution = institution_scope(session, actor, group_id, Permission.STUDENT_READ, institution)
    current = aliased(Section)
    academic_standing = current_standing()
    query = (
        select(
            Student, Application, Institution.name, Section.name, current.id, current.name, academic_standing
        )
        .join(
            Application,
            (Application.id == Student.application_id) & (Application.group_id == Student.group_id),
        )
        .join(
            Institution,
            (Institution.id == Student.institution_id) & (Institution.group_id == Student.group_id),
        )
        .outerjoin(Section, Section.id == Student.initial_section_id)
        .outerjoin(current, current.id == effective_section_id())
        .where(
            Student.group_id == group_id,
            Application.applicant_name.icontains(q, autoescape=True)
            | Student.registration_number.icontains(q, autoescape=True),
        )
    )
    if institution:
        query = query.where(Student.institution_id == institution)
    if standing:
        query = query.where(academic_standing == standing)
    rows = session.execute(
        query.order_by(Student.registration_number, Student.id).offset(offset).limit(26)
    ).all()
    return {"items": [student_item(*row) for row in rows[:25]], "has_more": len(rows) > 25}

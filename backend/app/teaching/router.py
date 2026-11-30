from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import or_, select

from backend.app.academics.models import Course, Regulation
from backend.app.admissions.models import Application, Student
from backend.app.core.database import Database, commit, uid
from backend.app.core.schemas import Page
from backend.app.directory.catalog import Kind
from backend.app.directory.models import Program
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor
from backend.app.standing.state import REGISTERABLE, current_standing
from backend.app.teaching.electives import baskets_for_curricula, full_elective_basket
from backend.app.teaching.equivalencies import equivalencies_for_curricula, equivalency_catalog
from backend.app.teaching.models import CurriculumCourse, Offering, Registration
from backend.app.teaching.prerequisites import missing_prerequisites, rules_for_curricula
from backend.app.teaching.schemas import (
    CurriculumInput,
    CurriculumView,
    OfferingChange,
    OfferingInput,
    OfferingView,
    RecordId,
    RegistrationChange,
    RegistrationView,
    StudentChoice,
)
from backend.app.teaching.scope import (
    academic_choices,
    authorized_path,
    institution_id,
    lock_institution,
    path_member,
)
from backend.app.teaching.service import (
    change_registration,
    curricula_for,
    curriculum_view,
    lock_offering,
    offering_context,
    offering_details,
    offerings_for,
    publish_curriculum,
    registered_count,
    registration_view,
    selected_course,
    student_query,
)
from backend.app.timetable.spaces import check_booked_space_capacity

router = APIRouter(prefix="/groups/{group_id}/teaching", tags=["Course delivery"])
Offset = Annotated[int, Query(ge=0, le=100_000)]
Search = Annotated[str, Query(max_length=160)]


class Choice(StrEnum):
    REGULATION = "regulation"
    SECTION = "section"


@router.get("/choices/{kind}")
def choices(group_id: str, kind: Choice, actor: CurrentActor, session: Database, q: Search = ""):
    return academic_choices(session, actor, group_id, Kind(kind), q)


@router.get("/catalog")
def catalog(
    group_id: str,
    regulation_id: RecordId,
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    offset: Offset = 0,
):
    path = authorized_path(session, actor, group_id, Kind.REGULATION, regulation_id, Permission.ACADEMIC_READ)
    program = path_member(path, Program)
    rows = session.scalars(
        select(Course)
        .where(
            Course.program_id == program.id,
            Course.active.is_(True),
            or_(Course.code.icontains(q, autoescape=True), Course.name.icontains(q, autoescape=True)),
        )
        .order_by(Course.code, Course.id)
        .offset(offset)
        .limit(26)
    ).all()
    return {
        "items": [
            {"id": row.id, "code": row.code, "name": row.name, "credits": str(row.credits)}
            for row in rows[:25]
        ],
        "has_more": len(rows) > 25,
    }


@router.get("/curricula", response_model=Page[CurriculumView])
def curricula(
    group_id: str, regulation_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    authorized_path(session, actor, group_id, Kind.REGULATION, regulation_id, Permission.ACADEMIC_READ)
    return curricula_for(session, regulation_id, offset)


@router.get("/equivalency-catalog")
def prior_courses(
    group_id: str,
    regulation_id: RecordId,
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    offset: Offset = 0,
):
    path = authorized_path(session, actor, group_id, Kind.REGULATION, regulation_id, Permission.ACADEMIC_PLAN)
    matches = equivalency_catalog(path, actor.access).where(
        or_(
            Course.code.icontains(q, autoescape=True),
            Course.name.icontains(q, autoescape=True),
            Program.name.icontains(q, autoescape=True),
        )
    )
    rows = session.execute(matches.order_by(Course.code, Course.id).offset(offset).limit(26)).all()
    return {
        "items": [
            {
                "id": course.id,
                "code": course.code,
                "name": course.name,
                "credits": str(course.credits),
                "program": program.name,
                "active": course.active,
            }
            for course, program, *_ in rows[:25]
        ],
        "has_more": len(rows) > 25,
    }


@router.post("/curricula", status_code=201, response_model=CurriculumView)
def publish(body: CurriculumInput, group_id: str, actor: CurrentActor, session: Database, request: Request):
    path = authorized_path(
        session, actor, group_id, Kind.REGULATION, body.regulation_id, Permission.ACADEMIC_PLAN, active=True
    )
    version, courses = publish_curriculum(session, path, body, actor)
    actor.record(
        session,
        request,
        group_id,
        "curriculum.published",
        version.id,
        institution_id=institution_id(path),
        data={
            "version": version.version,
            "course_count": len(courses),
            "prerequisite_count": version.prerequisite_count,
            "basket_count": version.basket_count,
            "equivalency_count": version.equivalency_count,
        },
    )
    rule_map = rules_for_curricula(session, [version.id])
    baskets = baskets_for_curricula(session, [version.id])
    rules = equivalencies_for_curricula(session, [version.id])
    result = curriculum_view(
        version, courses, rule_map.get(version.id, []), baskets.get(version.id, []), rules.get(version.id, [])
    )
    commit(session)
    return result


@router.get("/sections/{section_id}/offerings", response_model=Page[OfferingView])
def section_offerings(
    group_id: str, section_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.ACADEMIC_READ)
    return offerings_for(session, section_id, offset)


@router.get("/sections/{section_id}/curricula", response_model=Page[CurriculumView])
def section_curricula(
    group_id: str, section_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    path = authorized_path(session, actor, group_id, Kind.SECTION, section_id, Permission.ACADEMIC_READ)
    return curricula_for(session, path_member(path, Regulation).id, offset)


@router.post("/offerings", status_code=201, response_model=OfferingView)
def offer(body: OfferingInput, group_id: str, actor: CurrentActor, session: Database, request: Request):
    path = authorized_path(
        session, actor, group_id, Kind.SECTION, body.section_id, Permission.ACADEMIC_PLAN, active=True
    )
    snapshot = selected_course(session, path, body.curriculum_id, body.course_id)
    row = Offering(id=uid(), **body.model_dump())
    session.add(row)
    actor.record(
        session,
        request,
        group_id,
        "offering.created",
        row.id,
        institution_id=institution_id(path),
        data={"capacity": row.capacity},
    )
    result = offering_details(session, row, snapshot, 0)
    commit(session)
    return result


@router.patch("/offerings/{offering_id}", response_model=OfferingView)
def update_offering(
    body: OfferingChange,
    group_id: str,
    offering_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    row, path = offering_context(
        session,
        actor,
        group_id,
        offering_id,
        Permission.ACADEMIC_PLAN,
        active=body.registration_open,
    )
    lock_institution(session, path)
    lock_offering(session, row)
    if row.version != body.version:
        raise HTTPException(409, "The offering has changed. Refresh and try again")
    count = session.scalar(registered_count(row.id))
    if count > body.capacity:
        raise HTTPException(422, "Capacity cannot be below the number of active registrations")
    if body.capacity > row.capacity:
        check_booked_space_capacity(session, row.id, body.capacity)
    snapshot = session.get(CurriculumCourse, (row.curriculum_id, row.course_id))
    row.capacity = body.capacity
    row.registration_open = body.registration_open
    row.version += 1
    actor.record(
        session,
        request,
        group_id,
        "offering.updated",
        row.id,
        institution_id=institution_id(path),
        data={"capacity": row.capacity, "registration_open": row.registration_open},
    )
    result = offering_details(session, row, snapshot, count)
    commit(session)
    return result


@router.get("/offerings/{offering_id}/registrations", response_model=Page[RegistrationView])
def roster(group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0):
    offering, path = offering_context(session, actor, group_id, offering_id, Permission.ACADEMIC_REGISTER)
    rows = session.execute(
        student_query(group_id, institution_id(path))
        .add_columns(Registration)
        .join(
            Registration, (Registration.student_id == Student.id) & (Registration.offering_id == offering.id)
        )
        .order_by(Student.registration_number, Student.id)
        .offset(offset)
        .limit(26)
    ).all()
    return {
        "items": [registration_view(row, student, name) for student, name, row in rows[:25]],
        "has_more": len(rows) > 25,
    }


@router.get("/offerings/{offering_id}/students", response_model=list[StudentChoice])
def eligible_students(
    group_id: str, offering_id: RecordId, actor: CurrentActor, session: Database, q: Search = ""
):
    offering, path = offering_context(session, actor, group_id, offering_id, Permission.ACADEMIC_REGISTER)
    registered = select(Registration.student_id).where(
        Registration.offering_id == offering.id, Registration.withdrawn_at.is_(None)
    )
    inst_id = institution_id(path)
    rows = session.execute(
        student_query(group_id, inst_id, offering.section_id)
        .where(
            Student.id.not_in(registered),
            current_standing().in_(REGISTERABLE),
            ~missing_prerequisites(offering, Student.id, group_id, inst_id).exists(),
            ~full_elective_basket(offering, Student.id).exists(),
            or_(
                Student.registration_number.icontains(q, autoescape=True),
                Application.applicant_name.icontains(q, autoescape=True),
            ),
        )
        .order_by(Student.registration_number, Student.id)
        .limit(50)
    )
    return [
        {"id": row.id, "name": name, "registration_number": row.registration_number} for row, name in rows
    ]


@router.put("/offerings/{offering_id}/registrations/{student_id}", response_model=RegistrationView)
def set_registration(
    body: RegistrationChange,
    group_id: str,
    offering_id: RecordId,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    offering, path = offering_context(
        session, actor, group_id, offering_id, Permission.ACADEMIC_REGISTER, active=body.registered, lock=True
    )
    inst_id = institution_id(path)
    session.scalar(
        select(Student.id)
        .where(Student.id == student_id, Student.group_id == group_id, Student.institution_id == inst_id)
        .with_for_update()
    )
    query = student_query(group_id, inst_id, offering.section_id if body.registered else None).where(
        Student.id == student_id
    )
    if not body.registered:
        query = query.join(
            Registration, (Registration.student_id == Student.id) & (Registration.offering_id == offering.id)
        )
    candidate = session.execute(query).first()
    if candidate is None:
        raise HTTPException(404, "Student is outside this course offering section")
    student, name = candidate
    row, changed = change_registration(session, offering, student, body.registered)
    if changed:
        action = "registration.added" if body.registered else "registration.withdrawn"
        actor.record(
            session,
            request,
            group_id,
            action,
            student.id,
            institution_id=inst_id,
            data={"offering_id": offering.id},
        )
    result = registration_view(row, student, name)
    commit(session)
    return result

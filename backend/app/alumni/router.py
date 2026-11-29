from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import extract, or_, select

from backend.app.admissions.models import Application, Student
from backend.app.admissions.service import scoped_student
from backend.app.alumni.models import AlumniRecord
from backend.app.alumni.schemas import AlumniEdit, AlumniSummary, AlumniView
from backend.app.core.database import Database, commit, iso_utc, utcnow
from backend.app.core.schemas import Page
from backend.app.directory.models import Institution
from backend.app.graduation.models import Graduation
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.teaching.schemas import RecordId

router = APIRouter(prefix="/groups/{group_id}/alumni", tags=["Alumni"])
Search = Annotated[str, Query(max_length=160)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
Year = Annotated[int | None, Query(ge=1900, le=9999)]
Status = Literal["active", "archived"]


def alumni_query(group_id):
    return (
        select(
            AlumniRecord,
            Graduation,
            Student.registration_number,
            Application.applicant_name,
            Institution.name,
        )
        .join(
            Graduation,
            (Graduation.id == AlumniRecord.graduation_id)
            & (Graduation.group_id == AlumniRecord.group_id)
            & (Graduation.institution_id == AlumniRecord.institution_id),
        )
        .join(
            Student,
            (Student.id == AlumniRecord.student_id)
            & (Student.group_id == AlumniRecord.group_id)
            & (Student.institution_id == AlumniRecord.institution_id),
        )
        .join(
            Application,
            (Application.id == Student.application_id) & (Application.group_id == Student.group_id),
        )
        .join(
            Institution,
            (Institution.id == Student.institution_id) & (Institution.group_id == Student.group_id),
        )
        .where(AlumniRecord.group_id == group_id, Graduation.awarded_at.is_not(None))
    )


def summary(record, graduation, registration, name, institution):
    return AlumniSummary(
        student_id=record.student_id,
        name=name,
        registration_number=registration,
        institution_name=institution,
        credential=graduation.credential,
        award_date=graduation.award_date,
        employer=record.employer,
        position=record.position,
        archived=record.archived,
    )


def alumni_profile(row):
    record = row[0]
    return AlumniView(
        **summary(*row).model_dump(),
        contact_email=record.contact_email,
        employment_city=record.employment_city,
        converted_at=iso_utc(record.converted_at),
        version=record.version,
    )


def alumni_for(session, student):
    return session.execute(
        alumni_query(student.group_id).where(
            AlumniRecord.student_id == student.id,
            AlumniRecord.institution_id == student.institution_id,
        )
    ).one_or_none()


def awarded_graduation(session, student):
    row = session.scalar(
        select(Graduation).where(
            Graduation.student_id == student.id,
            Graduation.group_id == student.group_id,
            Graduation.institution_id == student.institution_id,
            Graduation.awarded_at.is_not(None),
        )
    )
    if row is None:
        raise HTTPException(409, "An awarded graduation is required for alumni conversion")
    return row


@router.get("", response_model=Page[AlumniSummary])
def alumni_directory(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    institution: RecordId | None = None,
    graduation_year: Year = None,
    status: Status | None = None,
    q: Search = "",
    offset: Offset = 0,
):
    institution = institution_scope(session, actor, group_id, Permission.ALUMNI_READ, institution)
    query = alumni_query(group_id)
    if institution:
        query = query.where(AlumniRecord.institution_id == institution)
    if graduation_year is not None:
        query = query.where(extract("year", Graduation.award_date) == graduation_year)
    if status:
        query = query.where(AlumniRecord.archived.is_(status == "archived"))
    if q:
        query = query.where(
            or_(
                Student.registration_number.icontains(q, autoescape=True),
                Application.applicant_name.icontains(q, autoescape=True),
                Graduation.credential.icontains(q, autoescape=True),
                AlumniRecord.employer.icontains(q, autoescape=True),
            )
        )
    rows = session.execute(
        query.order_by(Graduation.award_date.desc(), Student.registration_number, Student.id)
        .offset(offset)
        .limit(26)
    ).all()
    return {"items": [summary(*row) for row in rows[:25]], "has_more": len(rows) > 25}


@router.get("/{student_id}", response_model=AlumniView | None)
def show_alumnus(group_id: str, student_id: RecordId, actor: CurrentActor, session: Database):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.ALUMNI_READ)
    awarded_graduation(session, student)
    row = alumni_for(session, student)
    return alumni_profile(row) if row else None


@router.put("/{student_id}", response_model=AlumniView)
def convert_graduate(
    group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, request: Request
):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.ALUMNI_MANAGE, lock=True)
    award = awarded_graduation(session, student)
    row = alumni_for(session, student)
    if row is not None:
        return alumni_profile(row)
    record = AlumniRecord(
        student_id=student.id,
        graduation_id=award.id,
        group_id=group_id,
        institution_id=student.institution_id,
        version=1,
        converted_at=utcnow(),
    )
    session.add(record)
    actor.record(
        session,
        request,
        group_id,
        "alumni.converted",
        student.id,
        institution_id=student.institution_id,
        data={"graduation_id": award.id},
    )
    session.flush()
    result = alumni_profile(alumni_for(session, student))
    commit(session)
    return result


@router.patch("/{student_id}", response_model=AlumniView)
def update_alumnus(
    body: AlumniEdit,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, _ = scoped_student(session, actor, group_id, student_id, Permission.ALUMNI_MANAGE, lock=True)
    row = alumni_for(session, student)
    if row is None:
        raise HTTPException(404, "Alumni record not found")
    record = row[0]
    if record.version != body.version:
        raise HTTPException(409, "This alumni record changed. Reload it and try again")
    updates = {
        field: value
        for field, value in body.model_dump(exclude={"version"}, exclude_unset=True).items()
        if value != getattr(record, field)
    }
    if updates:
        for field, value in updates.items():
            setattr(record, field, value)
        record.version += 1
        action = "alumni.updated"
        if "archived" in updates:
            action = "alumni.archived" if record.archived else "alumni.restored"
        actor.record(
            session,
            request,
            group_id,
            action,
            student.id,
            institution_id=student.institution_id,
            data={"fields": sorted(updates), "version": record.version},
        )
        commit(session)
    return alumni_profile(row)

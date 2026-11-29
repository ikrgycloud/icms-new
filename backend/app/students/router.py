from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select, update

from backend.app.admissions.service import scoped_student
from backend.app.core.database import Database, commit, iso_utc, uid, utcnow
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor
from backend.app.students.models import StudentContact, StudentProfile
from backend.app.students.schemas import ContactInput, ContactView, ProfileInput, ProfileView
from backend.app.teaching.schemas import RecordId

router = APIRouter(prefix="/groups/{group_id}/students/{student_id}/profile", tags=["Student profiles"])


def contact_for(session, profile, contact_id):
    contact = session.scalar(
        select(StudentContact).where(
            StudentContact.id == contact_id,
            StudentContact.student_id == profile.student_id,
            StudentContact.group_id == profile.group_id,
            StudentContact.institution_id == profile.institution_id,
        )
    )
    if contact is None:
        raise HTTPException(404, "Student contact not found")
    return contact


def editable_profile(session, actor, group_id, student_id, version):
    student, application = scoped_student(
        session, actor, group_id, student_id, Permission.STUDENT_PROFILE_MANAGE, lock=True
    )
    profile = session.get(StudentProfile, student.id)
    if profile is None:
        profile = StudentProfile(
            student_id=student.id,
            group_id=student.group_id,
            institution_id=student.institution_id,
            email=application.email,
            version=0,
        )
    if profile.version != version:
        raise HTTPException(409, "The student profile changed. Reload it and try again")
    return profile


def save_profile(session, profile):
    profile.version += 1
    profile.updated_at = utcnow()
    session.add(profile)
    session.flush()


def save_contact(session, profile, contact, body):
    if body.is_primary:
        session.execute(
            update(StudentContact)
            .where(
                StudentContact.student_id == profile.student_id,
                StudentContact.group_id == profile.group_id,
                StudentContact.institution_id == profile.institution_id,
                StudentContact.kind == contact.kind,
                StudentContact.id != contact.id,
                StudentContact.is_primary.is_(True),
            )
            .values(is_primary=False)
        )
    for field, value in body.model_dump(exclude={"version", "kind"}).items():
        setattr(contact, field, value)
    session.add(contact)


def record_contact_change(session, request, actor, profile, contact, action):
    actor.record(
        session,
        request,
        profile.group_id,
        f"student.contact_{action}",
        profile.student_id,
        institution_id=profile.institution_id,
        data={"contact_id": contact.id, "kind": contact.kind, "version": profile.version},
    )


@router.get("", response_model=ProfileView)
def student_profile(group_id: str, student_id: RecordId, actor: CurrentActor, session: Database):
    student, application = scoped_student(
        session, actor, group_id, student_id, Permission.STUDENT_PROFILE_READ
    )
    records = session.execute(
        select(StudentProfile, StudentContact)
        .outerjoin(StudentContact)
        .where(
            StudentProfile.student_id == student.id,
            StudentProfile.group_id == group_id,
            StudentProfile.institution_id == student.institution_id,
        )
        .order_by(
            StudentContact.kind, StudentContact.is_primary.desc(), StudentContact.name, StudentContact.id
        )
    ).all()
    profile = records[0][0] if records else None
    return ProfileView(
        student_id=student.id,
        legal_name=application.applicant_name,
        registration_number=student.registration_number,
        intake=application.intake,
        preferred_name=profile.preferred_name if profile else None,
        birth_date=profile.birth_date if profile else None,
        email=profile.email if profile else application.email,
        phone=profile.phone if profile else None,
        address=profile.address if profile else None,
        version=profile.version if profile else 0,
        updated_at=iso_utc(profile.updated_at) if profile else None,
        contacts=[ContactView.model_validate(contact) for _, contact in records if contact is not None],
    )


@router.patch("", status_code=204)
def update_profile(
    body: ProfileInput,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    profile = editable_profile(session, actor, group_id, student_id, body.version)
    updates = {
        field: value
        for field, value in body.model_dump(exclude={"version"}, exclude_unset=True).items()
        if getattr(profile, field) != value
    }
    if not updates:
        return
    for field, value in updates.items():
        setattr(profile, field, value)
    save_profile(session, profile)
    actor.record(
        session,
        request,
        group_id,
        "student.profile_updated",
        profile.student_id,
        institution_id=profile.institution_id,
        data={"fields": sorted(updates), "version": profile.version},
    )
    commit(session)


@router.post("/contacts", status_code=201, response_model=ContactView)
def create_contact(
    body: ContactInput,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    profile = editable_profile(session, actor, group_id, student_id, body.version)
    contact = StudentContact(
        id=uid(),
        student_id=profile.student_id,
        group_id=profile.group_id,
        institution_id=profile.institution_id,
        kind=body.kind,
    )
    save_profile(session, profile)
    save_contact(session, profile, contact, body)
    record_contact_change(session, request, actor, profile, contact, "added")
    commit(session)
    return contact


@router.put("/contacts/{contact_id}", status_code=204)
def update_contact(
    body: ContactInput,
    group_id: str,
    student_id: RecordId,
    contact_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    profile = editable_profile(session, actor, group_id, student_id, body.version)
    contact = contact_for(session, profile, contact_id)
    if contact.kind != body.kind:
        raise HTTPException(422, "Contact type is fixed when the contact is added")
    save_profile(session, profile)
    save_contact(session, profile, contact, body)
    record_contact_change(session, request, actor, profile, contact, "updated")
    commit(session)


@router.delete("/contacts/{contact_id}", status_code=204)
def remove_contact(
    group_id: str,
    student_id: RecordId,
    contact_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
    version: Annotated[int, Query(ge=0)],
):
    profile = editable_profile(session, actor, group_id, student_id, version)
    contact = contact_for(session, profile, contact_id)
    save_profile(session, profile)
    session.delete(contact)
    record_contact_change(session, request, actor, profile, contact, "removed")
    commit(session)

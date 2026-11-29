import secrets
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from backend.app.admissions.service import scoped_student
from backend.app.core.database import Database, commit, iso_utc, utcnow
from backend.app.directory.models import Institution
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor, institution_scope
from backend.app.standing.state import REGISTERABLE, standing_version
from backend.app.students.card_schemas import (
    CardView,
    IssueCard,
    IssuedCard,
    RevokeCard,
    StudentCards,
    VerifyCard,
)
from backend.app.students.cards import StudentIdCard
from backend.app.teaching.schemas import RecordId

router = APIRouter(prefix="/groups/{group_id}", tags=["Student ID cards"])
Offset = Annotated[int, Query(ge=0, le=100_000)]
CardNumber = Annotated[str, Query(pattern=r"^[0-9A-F]{16}$")]


def cards_for(student):
    return select(StudentIdCard).where(
        StudentIdCard.student_id == student.id,
        StudentIdCard.group_id == student.group_id,
        StudentIdCard.institution_id == student.institution_id,
    )


def current_card(session, student):
    return session.scalar(cards_for(student).where(StudentIdCard.revoked_at.is_(None)))


def show_card(card, standing):
    if card.revoked_at is not None:
        status = "revoked"
    elif card.valid_until < utcnow().date():
        status = "expired"
    elif standing not in REGISTERABLE:
        status = "on_hold"
    else:
        status = "valid"
    return IssuedCard(
        number=card.number,
        student_name=card.student_name,
        registration_number=card.registration_number,
        institution_name=card.institution_name,
        issued_on=card.issued_on,
        valid_until=card.valid_until,
        status=status,
        revoked_at=iso_utc(card.revoked_at) if card.revoked_at else None,
        revocation_reason=card.revocation_reason,
    )


def retire_card(session, request, actor, card, reason):
    card.revoked_at = utcnow()
    card.revocation_reason = reason
    actor.record(
        session,
        request,
        card.group_id,
        "student_card.revoked",
        card.student_id,
        institution_id=card.institution_id,
        data={"card_number": card.number},
    )


@router.get("/students/{student_id}/id-cards", response_model=StudentCards)
def student_cards(
    group_id: str, student_id: RecordId, actor: CurrentActor, session: Database, offset: Offset = 0
):
    student, application = scoped_student(session, actor, group_id, student_id, Permission.STUDENT_CARD_READ)
    standing, _ = standing_version(session, student.id)
    active = current_card(session, student)
    rows = session.scalars(
        cards_for(student)
        .order_by(StudentIdCard.created_at.desc(), StudentIdCard.number)
        .offset(offset)
        .limit(26)
    ).all()
    return StudentCards(
        name=application.applicant_name,
        registration_number=student.registration_number,
        current_card=show_card(active, standing) if active else None,
        eligible_to_issue=standing in REGISTERABLE,
        items=[show_card(card, standing) for card in rows[:25]],
        has_more=len(rows) > 25,
    )


@router.post("/students/{student_id}/id-cards", response_model=IssuedCard)
def issue_card(
    body: IssueCard,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    student, application = scoped_student(
        session, actor, group_id, student_id, Permission.STUDENT_CARD_ISSUE, lock=True
    )
    standing, _ = standing_version(session, student.id)
    if standing not in REGISTERABLE:
        raise HTTPException(409, "The student's current standing prevents card issuance")
    now = utcnow()
    if body.valid_until < now.date():
        raise HTTPException(422, "The card must be valid through its issue date")
    old = current_card(session, student)
    if old is not None:
        if old.valid_until >= now.date():
            if old.valid_until == body.valid_until:
                return show_card(old, standing)
            raise HTTPException(409, "Revoke the current card before issuing a replacement")
        retire_card(session, request, actor, old, "Replaced after expiry")
        session.flush()
    institution = session.get(Institution, student.institution_id)
    card = StudentIdCard(
        number=secrets.token_hex(8).upper(),
        student_id=student.id,
        group_id=group_id,
        institution_id=student.institution_id,
        student_name=application.applicant_name,
        registration_number=student.registration_number,
        institution_name=institution.name,
        issued_on=now.date(),
        valid_until=body.valid_until,
        created_at=now,
    )
    session.add(card)
    actor.record(
        session,
        request,
        group_id,
        "student_card.issued",
        student.id,
        institution_id=student.institution_id,
        data={"card_number": card.number, "valid_until": body.valid_until.isoformat()},
    )
    result = show_card(card, standing)
    commit(session)
    return result


@router.post("/students/{student_id}/id-cards/revoke", response_model=IssuedCard)
def revoke_card(
    body: RevokeCard,
    group_id: str,
    student_id: RecordId,
    actor: CurrentActor,
    session: Database,
    request: Request,
    number: CardNumber,
):
    student, _ = scoped_student(
        session, actor, group_id, student_id, Permission.STUDENT_CARD_ISSUE, lock=True
    )
    card = session.scalar(cards_for(student).where(StudentIdCard.number == number))
    if card is None:
        raise HTTPException(404, "Student ID card not found")
    if card.revoked_at is None:
        retire_card(session, request, actor, card, body.reason)
        commit(session)
    elif card.revocation_reason != body.reason:
        raise HTTPException(409, "This card was already revoked")
    return show_card(card, "active")


@router.post("/student-cards/verify", response_model=CardView)
def verify_card(body: VerifyCard, group_id: str, actor: CurrentActor, session: Database):
    permission = Permission.STUDENT_CARD_VERIFY
    institution = institution_scope(session, actor, group_id, permission)
    query = select(StudentIdCard).where(
        StudentIdCard.group_id == group_id, StudentIdCard.number == body.number
    )
    if institution:
        query = query.where(StudentIdCard.institution_id == institution)
    card = session.scalar(query)
    if card is None:
        raise HTTPException(404, "Student ID card not found")
    institution_scope(session, actor, group_id, permission, card.institution_id)
    standing, _ = standing_version(session, card.student_id)
    return CardView.model_validate(show_card(card, standing).model_dump())

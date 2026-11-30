from fastapi import HTTPException
from sqlalchemy import exists, select

from backend.app.admissions.models import Student
from backend.app.core.database import iso_utc
from backend.app.core.schemas import Named
from backend.app.directory.catalog import Kind
from backend.app.governance.models import Approval
from backend.app.identity.permissions import Permission
from backend.app.placements.models import SectionChange
from backend.app.placements.schemas import SectionChangeView, SectionPlacementReview
from backend.app.progression.models import CurrentPlacement
from backend.app.progression.service import path_label
from backend.app.standing.state import REGISTERABLE, latest_change, standing_version
from backend.app.teaching.models import Offering, Registration
from backend.app.teaching.scope import authorized_path, institution_id


def current_position(session, student):
    position = session.get(CurrentPlacement, student.id, populate_existing=True)
    if position is None:
        return student.initial_section_id, None
    return position.section_id, position.section_change_id or position.rollover_id


def available_readmission(session, student):
    change = session.scalar(latest_change(student.id))
    if change is None or change.action != "readmit":
        return None
    used = session.scalar(
        select(
            exists(
                select(SectionChange.id).where(
                    SectionChange.readmission_id == change.id, SectionChange.applied_at.is_not(None)
                )
            )
        )
    )
    return None if used else change.id


def require_readmission(session, student, readmission_id):
    if readmission_id is not None and readmission_id != available_readmission(session, student):
        raise HTTPException(409, "Select an unused, current approved readmission")


def section_path(session, actor, student, section_id, permission, *, active=False):
    path = authorized_path(
        session, actor, student.group_id, Kind.SECTION, section_id, permission, active=active
    )
    if institution_id(path) != student.institution_id:
        raise HTTPException(404, "Section not found in the student's institution")
    return path


def section_name(session, actor, student, section_id, permission):
    if section_id is None:
        return None
    path = section_path(session, actor, student, section_id, permission)
    return Named(id=section_id, name=path_label(path))


def placement_hold(session, student, section_id):
    if standing_version(session, student.id)[0] not in REGISTERABLE:
        return "The student's academic standing blocks reassignment"
    if section_id and session.scalar(
        select(
            exists(
                select(Registration.student_id)
                .join(Offering, Offering.id == Registration.offering_id)
                .where(
                    Registration.student_id == student.id,
                    Offering.section_id == section_id,
                    Registration.withdrawn_at.is_(None),
                )
            )
        )
    ):
        return "Withdraw active source course registrations before requesting or applying a section change"
    return None


def requests_for(student):
    return (
        select(SectionChange, Approval)
        .join(
            Approval,
            (Approval.id == SectionChange.id)
            & (Approval.group_id == SectionChange.group_id)
            & (Approval.institution_id == SectionChange.institution_id),
        )
        .where(
            SectionChange.student_id == student.id,
            SectionChange.group_id == student.group_id,
            SectionChange.institution_id == student.institution_id,
        )
    )


def active_request(session, student):
    return session.scalar(
        requests_for(student)
        .with_only_columns(SectionChange.id)
        .where(
            SectionChange.applied_at.is_(None),
            SectionChange.closed_at.is_(None),
            Approval.status.in_(("pending", "approved")),
        )
        .limit(1)
    )


def change_view(session, actor, student, change, approval, permission):
    return SectionChangeView(
        id=change.id,
        source=section_name(session, actor, student, change.source_section_id, permission),
        target=section_name(session, actor, student, change.target_section_id, permission),
        readmission_id=change.readmission_id,
        reason=change.reason,
        status="applied" if change.applied_at else "closed" if change.closed_at else approval.status,
        submitted_at=iso_utc(approval.submitted_at),
        version=approval.version,
        applied_at=iso_utc(change.applied_at) if change.applied_at else None,
        closed_at=iso_utc(change.closed_at) if change.closed_at else None,
        closure_reason=change.closure_reason,
    )


def placement_review(session, actor, approval):
    permission = Permission.SECTION_PLACEMENT_READ
    if permission not in actor.access.permissions:
        return None
    change = session.get(SectionChange, approval.id)
    if (
        change is None
        or change.group_id != approval.group_id
        or change.institution_id != approval.institution_id
    ):
        return None
    student = session.get(Student, change.student_id)
    source = section_name(session, actor, student, change.source_section_id, permission)
    target = section_name(session, actor, student, change.target_section_id, permission)
    return SectionPlacementReview(
        student_id=student.id,
        registration_number=student.registration_number,
        source_name=source.name if source else None,
        target_name=target.name,
        readmission_id=change.readmission_id,
        reason=change.reason,
    )

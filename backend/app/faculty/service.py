from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import aliased

from backend.app.core.database import iso_utc, lock_versioned
from backend.app.core.schemas import Named
from backend.app.directory.catalog import Kind
from backend.app.directory.models import Campus, Department, Institution
from backend.app.faculty.models import FacultyAllocation, FacultyMember
from backend.app.faculty.schemas import AllocationView
from backend.app.teaching.scope import authorized_path, path_member
from backend.app.timetable.models import TeachingSession


def lock_institution(session, path):
    institution = path_member(path, Institution)
    lock_versioned(session, institution)
    return institution


def faculty_context(session, actor, group_id, faculty_id, permission):
    actor.require(group_id, permission)
    faculty = session.scalar(
        select(FacultyMember).where(FacultyMember.id == faculty_id, FacultyMember.group_id == group_id)
    )
    if faculty is None:
        raise HTTPException(404, "Faculty record not found")
    path = authorized_path(session, actor, group_id, Kind.DEPARTMENT, faculty.department_id, permission)
    return faculty, path


def available_faculty(institution_id, path, access):
    query = (
        select(FacultyMember)
        .join(Department)
        .join(Campus, Campus.id == Department.campus_id)
        .where(
            FacultyMember.institution_id == institution_id,
            FacultyMember.active.is_(True),
            Department.active.is_(True),
            Campus.active.is_(True),
        )
    )
    if access.scope_kind in {Kind.GROUP, Kind.INSTITUTION}:
        return query
    if access.scope_kind == Kind.CAMPUS:
        return query.where(Department.campus_id == access.scope_id)
    return query.where(FacultyMember.department_id == path_member(path, Department).id)


def allocation_view(allocation, faculty):
    return AllocationView(
        id=allocation.id,
        faculty_id=faculty.id,
        staff_number=faculty.staff_number,
        faculty_name=faculty.name,
        role=allocation.role,
        starts_on=allocation.starts_on,
        ends_on=allocation.ends_on,
        version=allocation.version,
        cancelled_at=iso_utc(allocation.cancelled_at) if allocation.cancelled_at else None,
    )


def current_allocations(allocation, when):
    return and_(allocation.cancelled_at.is_(None), allocation.starts_on <= when, allocation.ends_on >= when)


def faculty_timetable_conflict(session, offering_id, period, meeting_id):
    other = aliased(FacultyAllocation)
    conflict = (
        select(FacultyMember.name)
        .select_from(FacultyAllocation)
        .join(FacultyMember, FacultyMember.id == FacultyAllocation.faculty_id)
        .join(other, other.faculty_id == FacultyAllocation.faculty_id)
        .join(TeachingSession, TeachingSession.offering_id == other.offering_id)
        .where(
            FacultyAllocation.offering_id == offering_id,
            other.offering_id != offering_id,
            current_allocations(FacultyAllocation, period.session_date),
            current_allocations(other, period.session_date),
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.session_date == period.session_date,
            TeachingSession.starts_at < period.ends_at,
            TeachingSession.ends_at > period.starts_at,
        )
    )
    if meeting_id:
        conflict = conflict.where(TeachingSession.id != meeting_id)
    return session.scalar(conflict.order_by(FacultyMember.name, FacultyMember.id).limit(1))


def allocation_overlap(session, offering_id, body):
    return session.scalar(
        select(FacultyAllocation.id)
        .where(
            FacultyAllocation.offering_id == offering_id,
            FacultyAllocation.cancelled_at.is_(None),
            FacultyAllocation.starts_on <= body.ends_on,
            FacultyAllocation.ends_on >= body.starts_on,
            or_(
                FacultyAllocation.faculty_id == body.faculty_id,
                and_(FacultyAllocation.role == "lead", body.role == "lead"),
            ),
        )
        .limit(1)
    )


def existing_timetable_conflict(session, offering_id, body):
    own_class = aliased(TeachingSession)
    other_class = aliased(TeachingSession)
    return session.scalar(
        select(own_class.session_date)
        .select_from(own_class)
        .join(
            other_class,
            (other_class.session_date == own_class.session_date)
            & (other_class.starts_at < own_class.ends_at)
            & (other_class.ends_at > own_class.starts_at),
        )
        .join(FacultyAllocation, FacultyAllocation.offering_id == other_class.offering_id)
        .where(
            own_class.offering_id == offering_id,
            other_class.offering_id != offering_id,
            own_class.session_date.between(body.starts_on, body.ends_on),
            own_class.cancelled_at.is_(None),
            other_class.cancelled_at.is_(None),
            FacultyAllocation.faculty_id == body.faculty_id,
            current_allocations(FacultyAllocation, other_class.session_date),
        )
        .order_by(own_class.session_date)
        .limit(1)
    )


def faculty_on_sessions(session, meeting_ids):
    records = session.execute(
        select(TeachingSession.id, FacultyMember.id, FacultyMember.name)
        .select_from(TeachingSession)
        .join(FacultyAllocation, FacultyAllocation.offering_id == TeachingSession.offering_id)
        .join(FacultyMember, FacultyMember.id == FacultyAllocation.faculty_id)
        .where(
            TeachingSession.id.in_(meeting_ids),
            current_allocations(FacultyAllocation, TeachingSession.session_date),
        )
        .order_by(FacultyAllocation.role.desc(), FacultyMember.name, FacultyMember.id)
    )
    result = defaultdict(list)
    for meeting_id, faculty_id, name in records:
        result[meeting_id].append(Named(id=faculty_id, name=name))
    return result

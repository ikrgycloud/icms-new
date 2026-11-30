from fastapi import HTTPException
from sqlalchemy import and_, exists, or_, select

from backend.app.academics.calendars import holiday_on
from backend.app.academics.models import Semester
from backend.app.academics.policies import lock_year
from backend.app.admissions.models import Application, Student
from backend.app.core.database import lock_versioned
from backend.app.directory.catalog import Kind, lookup, require_active
from backend.app.directory.models import Campus, Group, Room
from backend.app.faculty.planning import check_session_planning
from backend.app.faculty.service import faculty_on_sessions, faculty_timetable_conflict
from backend.app.identity.permissions import Permission
from backend.app.teaching.models import CurriculumCourse, Offering, Registration
from backend.app.teaching.scope import path_member
from backend.app.teaching.service import offering_context
from backend.app.timetable.corrections import effective_mark
from backend.app.timetable.models import Attendance, TeachingSession
from backend.app.timetable.schemas import SessionView
from backend.app.timetable.spaces import check_teaching_space


def session_context(session, actor, group_id, session_id, permission: Permission):
    actor.require(group_id, permission)
    meeting = session.get(TeachingSession, session_id)
    if meeting is None:
        raise HTTPException(404, "Teaching session not found")
    offering, path = offering_context(session, actor, group_id, meeting.offering_id, permission)
    return meeting, offering, path


def lock_campus(session, path):
    campus = path_member(path, Campus)
    lock_versioned(session, campus)
    return campus


def check_schedule_version(session, meeting, version):
    lock_versioned(session, meeting)
    if meeting.version != version:
        raise HTTPException(409, "This session has changed. Refresh and try again")
    if meeting.cancelled_at or session.scalar(select(exists().where(Attendance.session_id == meeting.id))):
        raise HTTPException(
            409, "Cancelled sessions and sessions with attendance cannot be rescheduled or cancelled"
        )


def check_period(session, path, offering, period, campus, session_kind, *, meeting_id=None):
    semester = path_member(path, Semester)
    year = lock_year(session, semester.academic_year_id)
    session.refresh(semester)
    require_active(path)
    if not semester.active or not semester.starts_on <= period.session_date <= semester.ends_on:
        raise HTTPException(422, "Schedule this session within its active teaching semester")
    holiday = holiday_on(session, year.id, period.session_date)
    if holiday:
        raise HTTPException(409, f"A published holiday blocks teaching on this date ({holiday})")
    group = path_member(path, Group)
    room_path = lookup(session, Kind.ROOM, group.id, period.room_id)
    room = room_path[0]
    if room.campus_id != campus.id:
        raise HTTPException(422, "Choose a room on the section's campus")
    require_active(room_path)
    session.refresh(offering)
    check_teaching_space(room, offering, session_kind)
    conflict = (
        select(TeachingSession.id)
        .join(Offering)
        .where(
            TeachingSession.session_date == period.session_date,
            TeachingSession.cancelled_at.is_(None),
            TeachingSession.starts_at < period.ends_at,
            TeachingSession.ends_at > period.starts_at,
            or_(TeachingSession.room_id == room.id, Offering.section_id == offering.section_id),
        )
    )
    if meeting_id:
        conflict = conflict.where(TeachingSession.id != meeting_id)
    if session.scalar(conflict.limit(1)):
        raise HTTPException(409, "This room or section already has a session during that time")
    faculty = faculty_timetable_conflict(session, offering.id, period, meeting_id)
    if faculty:
        raise HTTPException(409, f"{faculty} already has a teaching session during that time")
    check_session_planning(session, offering.id, period, meeting_id)
    return room


def session_status(meeting, has_marks):
    if meeting.cancelled_at:
        return "cancelled"
    if meeting.finalized_at:
        return "finalized"
    return "draft" if has_marks else "scheduled"


def session_view(meeting, snapshot, room, has_marks=False, faculty=()):
    return SessionView(
        id=meeting.id,
        offering_id=meeting.offering_id,
        course_code=snapshot.code,
        course_name=snapshot.name,
        room_id=room.id,
        room_name=room.name,
        room_kind=room.room_kind,
        room_capacity=room.room_capacity,
        session_date=meeting.session_date,
        starts_at=meeting.starts_at,
        ends_at=meeting.ends_at,
        version=meeting.version,
        status=session_status(meeting, has_marks),
        session_kind=meeting.session_kind,
        faculty=list(faculty),
    )


def recent_sessions(session, section_id, offset, session_kind=None):
    query = (
        select(
            TeachingSession,
            CurriculumCourse,
            Room,
            exists().where(Attendance.session_id == TeachingSession.id),
        )
        .select_from(TeachingSession)
        .join(Offering, Offering.id == TeachingSession.offering_id)
        .join(
            CurriculumCourse,
            (CurriculumCourse.curriculum_id == Offering.curriculum_id)
            & (CurriculumCourse.course_id == Offering.course_id),
        )
        .join(Room, Room.id == TeachingSession.room_id)
        .where(Offering.section_id == section_id)
    )
    if session_kind:
        query = query.where(TeachingSession.session_kind == session_kind)
    records = session.execute(
        query.order_by(
            TeachingSession.session_date.desc(), TeachingSession.starts_at.desc(), TeachingSession.id
        )
        .offset(offset)
        .limit(26)
    ).all()
    page = records[:25]
    faculties = faculty_on_sessions(session, [row[0].id for row in page]) if page else {}
    return {
        "items": [session_view(*item, faculty=faculties.get(item[0].id, ())) for item in page],
        "has_more": len(records) > 25,
    }


def attendance_roster(session, meeting, offering, group_id, institution_id):
    if meeting.cancelled_at:
        return []
    snapshot = (
        select(Attendance.session_id).where(Attendance.session_id == meeting.id).correlate(None).exists()
    )
    return session.execute(
        select(Student, Application.applicant_name, Attendance, effective_mark())
        .select_from(Student)
        .join(
            Application,
            (Application.id == Student.application_id) & (Application.group_id == Student.group_id),
        )
        .join(
            Registration, (Registration.student_id == Student.id) & (Registration.offering_id == offering.id)
        )
        .outerjoin(Attendance, (Attendance.student_id == Student.id) & (Attendance.session_id == meeting.id))
        .where(
            Student.group_id == group_id,
            Student.institution_id == institution_id,
            or_(Attendance.student_id.is_not(None), and_(Registration.withdrawn_at.is_(None), ~snapshot)),
        )
        .order_by(Student.registration_number, Student.id)
    ).all()


def attendance_view(meeting, roster):
    return {
        "version": meeting.version,
        "status": session_status(meeting, any(mark is not None for _, _, _, mark in roster)),
        "students": [
            {
                "id": student.id,
                "registration_number": student.registration_number,
                "name": name,
                "mark": mark,
            }
            for student, name, _, mark in roster
        ],
    }

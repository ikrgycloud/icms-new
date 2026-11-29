from fastapi import HTTPException
from sqlalchemy import and_, func, select

from backend.app.admissions.models import Application, Student
from backend.app.core.database import iso_utc, lock_versioned
from backend.app.governance.models import Approval
from backend.app.governance.service import ATTENDANCE_CORRECTION, record_submission, start_request
from backend.app.teaching.models import CurriculumCourse, Offering
from backend.app.timetable.models import Attendance, AttendanceCorrection, TeachingSession
from backend.app.timetable.schemas import CorrectionView


def effective_mark():
    approved = (
        select(AttendanceCorrection.requested_mark)
        .join(Approval, Approval.id == AttendanceCorrection.approval_id)
        .where(
            AttendanceCorrection.session_id == Attendance.session_id,
            AttendanceCorrection.student_id == Attendance.student_id,
            Approval.status == "approved",
        )
        .order_by(AttendanceCorrection.ordinal.desc())
        .limit(1)
        .correlate(Attendance)
        .scalar_subquery()
    )
    return func.coalesce(approved, Attendance.mark)


def correction_records(group_id):
    return (
        select(
            AttendanceCorrection,
            Approval,
            Student,
            Application.applicant_name,
            TeachingSession.session_date,
            CurriculumCourse.code,
        )
        .join(Approval, Approval.id == AttendanceCorrection.approval_id)
        .join(Student, Student.id == AttendanceCorrection.student_id)
        .join(
            Application,
            and_(
                Application.id == Student.application_id,
                Application.group_id == Student.group_id,
                Application.institution_id == Student.institution_id,
            ),
        )
        .join(TeachingSession, TeachingSession.id == AttendanceCorrection.session_id)
        .join(Offering, Offering.id == TeachingSession.offering_id)
        .join(
            CurriculumCourse,
            and_(
                CurriculumCourse.curriculum_id == Offering.curriculum_id,
                CurriculumCourse.course_id == Offering.course_id,
            ),
        )
        .where(AttendanceCorrection.group_id == group_id)
    )


def correction_view(correction, approval, student, name, session_date, course_code):
    return CorrectionView(
        approval_id=approval.id,
        student_id=student.id,
        student_name=name,
        registration_number=student.registration_number,
        course_code=course_code,
        session_date=session_date,
        previous_mark=correction.previous_mark,
        requested_mark=correction.requested_mark,
        reason=correction.reason,
        status=approval.status,
        submitted_at=iso_utc(approval.submitted_at),
    )


def find_correction(session, group_id, approval_id):
    row = session.execute(
        correction_records(group_id).where(AttendanceCorrection.approval_id == approval_id)
    ).one_or_none()
    return correction_view(*row) if row is not None else None


def correction_history(session, group_id, meeting_id, offset):
    rows = session.execute(
        correction_records(group_id)
        .where(AttendanceCorrection.session_id == meeting_id)
        .order_by(AttendanceCorrection.ordinal.desc())
        .offset(offset)
        .limit(26)
    ).all()
    return {"items": [correction_view(*row) for row in rows[:25]], "has_more": len(rows) > 25}


def create_correction(session, request, actor, group_id, institution_id, meeting, body):
    lock_versioned(session, meeting)
    if meeting.finalized_at is None:
        raise HTTPException(409, "Finalize attendance before requesting a correction")
    pair = (AttendanceCorrection.session_id == meeting.id, AttendanceCorrection.student_id == body.student_id)
    pending = session.scalar(
        select(AttendanceCorrection.approval_id)
        .join(Approval, Approval.id == AttendanceCorrection.approval_id)
        .where(*pair, Approval.status == "pending")
        .limit(1)
    )
    if pending is not None:
        raise HTTPException(409, "A correction for this student is already awaiting a decision")

    current = session.scalar(
        select(effective_mark())
        .select_from(Attendance)
        .where(Attendance.session_id == meeting.id, Attendance.student_id == body.student_id)
    )
    if current is None:
        raise HTTPException(404, "This student has no finalized mark for the session")
    if body.expected_mark != current:
        raise HTTPException(409, "The mark changed. Reload attendance and try again")
    if body.requested_mark == current:
        raise HTTPException(422, "Choose a different attendance mark")

    approval, template = start_request(
        session,
        actor,
        group_id,
        institution_id,
        ATTENDANCE_CORRECTION,
        f"Attendance correction · {meeting.id[:8].upper()}",
    )
    meeting.version += 1
    session.add(
        AttendanceCorrection(
            approval_id=approval.id,
            group_id=group_id,
            institution_id=institution_id,
            session_id=meeting.id,
            student_id=body.student_id,
            ordinal=meeting.version,
            previous_mark=current,
            requested_mark=body.requested_mark,
            reason=body.reason,
        )
    )
    record_submission(session, request, actor, approval, template)
    actor.record(
        session,
        request,
        group_id,
        "attendance.correction_requested",
        meeting.id,
        institution_id=institution_id,
        data={"approval_id": approval.id, "student_id": body.student_id},
    )
    return find_correction(session, group_id, approval.id)

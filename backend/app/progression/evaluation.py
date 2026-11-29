import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.academics.models import AcademicYear, Regulation, Section, Semester
from backend.app.admissions.models import Student
from backend.app.assessments.course_models import CourseResult, CourseResultBatch
from backend.app.assessments.service import roster_query
from backend.app.core.database import lock_versioned
from backend.app.directory.catalog import Kind, require_active
from backend.app.progression.models import ProgressionPolicy
from backend.app.progression.placement import effective_section_id
from backend.app.progression.schemas import Candidate, PolicyView
from backend.app.standing.state import current_standing
from backend.app.teaching.models import CurriculumCourse, Offering, Registration
from backend.app.teaching.scope import authorized_path, institution_id, path_member
from backend.app.timetable.corrections import effective_mark
from backend.app.timetable.models import Attendance, AttendancePolicy, TeachingSession
from backend.app.timetable.reporting import attendance_fraction
from backend.app.timetable.schemas import Mark


def transition_paths(session, actor, group_id, source_id, target_id, permission, *, active=True, lock=False):
    source = authorized_path(session, actor, group_id, Kind.SECTION, source_id, permission, active=active)
    target = authorized_path(session, actor, group_id, Kind.SECTION, target_id, permission, active=active)
    if path_member(source, Regulation).id != path_member(target, Regulation).id:
        raise HTTPException(422, "Choose a destination under the same academic regulation")
    if lock:
        # Serialize any rollover whose source or destination intersects this pair.
        for section in sorted([source[0], target[0]], key=lambda row: row.id):
            lock_versioned(session, section)
        require_active(source)
        require_active(target)
        for path in (source, target):
            session.refresh(path_member(path, Semester))
    if active and path_member(target, Semester).starts_on <= path_member(source, Semester).ends_on:
        raise HTTPException(422, "Choose a destination in a later teaching term")
    return source, target


def transition_kind(source, target):
    return (
        "semester" if path_member(source, AcademicYear).id == path_member(target, AcademicYear).id else "year"
    )


def current_policy(session, source):
    row = session.get(ProgressionPolicy, path_member(source, Regulation).id)
    if row is None:
        raise HTTPException(409, "Configure a progression policy for this regulation")
    return PolicyView.model_validate(row)


def credit_totals(session, cohort, source, policy):
    term = path_member(source, Semester)
    credit = (
        select(CourseResult.student_id, Offering.course_id, func.max(CourseResult.credits).label("credits"))
        .select_from(CourseResult)
        .join(CourseResultBatch, CourseResultBatch.id == CourseResult.batch_id)
        .join(Offering, Offering.id == CourseResult.offering_id)
        .join(Section, Section.id == Offering.section_id)
        .join(Semester, Semester.id == Section.semester_id)
        .join(AcademicYear, AcademicYear.id == Semester.academic_year_id)
        .where(
            CourseResult.student_id.in_(cohort),
            CourseResultBatch.published_at.is_not(None),
            CourseResult.outcome == "passed",
            AcademicYear.regulation_id == path_member(source, Regulation).id,
            Semester.ends_on <= term.ends_on,
        )
        .group_by(CourseResult.student_id, Offering.course_id)
    )
    if policy.credit_window == "term":
        credit = credit.where(Semester.id == term.id)
    by_course = credit.subquery()
    return dict(
        session.execute(
            select(by_course.c.student_id, func.sum(by_course.c.credits)).group_by(by_course.c.student_id)
        ).all()
    )


def registered_results(session, cohort, section_id):
    return session.execute(
        select(
            Registration.student_id,
            Offering.id,
            CurriculumCourse.code,
            CourseResult.outcome,
            CourseResult.percentage,
        )
        .select_from(Registration)
        .join(Offering, Offering.id == Registration.offering_id)
        .join(
            CurriculumCourse,
            (CurriculumCourse.curriculum_id == Offering.curriculum_id)
            & (CurriculumCourse.course_id == Offering.course_id),
        )
        .outerjoin(
            CourseResultBatch,
            (CourseResultBatch.offering_id == Offering.id) & CourseResultBatch.published_at.is_not(None),
        )
        .outerjoin(
            CourseResult,
            (CourseResult.student_id == Registration.student_id)
            & (CourseResult.batch_id == CourseResultBatch.id),
        )
        .where(
            Offering.section_id == section_id,
            Registration.student_id.in_(cohort),
            Registration.withdrawn_at.is_(None),
        )
        .order_by(CurriculumCourse.code, Offering.id)
    ).all()


def attendance_statuses(session, cohort, section_id):
    policies = {
        row.offering_id: row
        for row in session.scalars(
            select(AttendancePolicy)
            .join(Offering, Offering.id == AttendancePolicy.offering_id)
            .where(Offering.section_id == section_id)
        )
    }
    effective = effective_mark()
    counted = session.execute(
        select(
            TeachingSession.offering_id,
            Attendance.student_id,
            *(func.count().filter(effective == value).label(value.value) for value in Mark),
        )
        .select_from(Attendance)
        .join(TeachingSession, TeachingSession.id == Attendance.session_id)
        .join(Offering, Offering.id == TeachingSession.offering_id)
        .where(
            Offering.section_id == section_id,
            Attendance.student_id.in_(cohort),
            TeachingSession.finalized_at.is_not(None),
        )
        .group_by(TeachingSession.offering_id, Attendance.student_id)
    ).mappings()
    status = {}
    for row in counted:
        policy = policies.get(row["offering_id"])
        if policy is None:
            continue
        attended, total = attendance_fraction(row, policy)
        if total:
            status[row["student_id"], row["offering_id"]] = attended * 100 >= total * policy.minimum_percent
    return status


def evaluate(session, group_id, source, policy, exceptions):
    section = source[0]
    inst_id = institution_id(source)
    roster = (
        roster_query(group_id, inst_id)
        .add_columns(current_standing().label("standing"))
        .where(effective_section_id() == section.id)
    )
    students = session.execute(roster).mappings().all()
    if not students:
        raise HTTPException(409, "The source section has no students currently placed in it")
    cohort = roster.with_only_columns(Student.id).order_by(None)
    earned = credit_totals(session, cohort, source, policy)
    courses = defaultdict(list)
    for student_id, offering_id, code, outcome, percent in registered_results(session, cohort, section.id):
        courses[student_id].append((offering_id, code, outcome, percent))
    attendance = attendance_statuses(session, cohort, section.id) if policy.require_attendance else {}
    overrides = {record.student_id: record.reason for record in exceptions}
    rows = []
    for student in students:
        student_id = student["id"]
        credits = earned.get(student_id, Decimal("0.00"))
        reasons = []
        backlogs = []
        standing = student["standing"]
        if standing != "active":
            reasons.append(f"Academic standing is {standing}")
        if credits < policy.minimum_credits:
            reasons.append("Earned credits below the minimum")
        if not courses[student_id]:
            reasons.append("No current course registrations in the source section")
        for offering_id, code, result, percentage in courses[student_id]:
            if result in (None, "incomplete"):
                reasons.append(f"{code} has no complete published result")
            if result == "failed":
                backlogs.append(code)
            if (
                percentage is not None
                and policy.minimum_result_percent is not None
                and percentage < policy.minimum_result_percent
            ):
                reasons.append(f"{code} result below the minimum")
            if policy.require_attendance:
                eligible = attendance.get((student_id, offering_id))
                if eligible is None:
                    reasons.append(f"{code} attendance eligibility unavailable")
                elif not eligible:
                    reasons.append(f"{code} attendance below the minimum")
        if len(backlogs) > policy.maximum_backlogs:
            reasons.append("Backlog limit exceeded")
        exception = overrides.pop(student_id, None)
        if exception and standing != "active":
            raise HTTPException(422, "Resolve the student's academic standing before proposing an exception")
        if exception and (not policy.allow_exceptions or not reasons):
            raise HTTPException(422, "Policy exceptions apply only to held students and must be enabled")
        rows.append(
            Candidate(
                id=student_id,
                name=student["name"],
                registration_number=student["registration_number"],
                credits=credits,
                backlogs=backlogs,
                reasons=reasons,
                outcome="exception" if exception else "held" if reasons else "eligible",
                exception_reason=exception,
            )
        )
    if overrides:
        raise HTTPException(409, "An exception student is outside the current source roster")
    return rows


def rollup(outcomes):
    counts = Counter(outcomes)
    return {key: counts[key] for key in ("eligible", "held", "exception")}


def preview_token(source_id, target_id, policy, rows):
    normalized = {
        "source": source_id,
        "target": target_id,
        "policy": policy.model_dump(mode="json"),
        "rows": [
            row.model_dump(mode="json", exclude={"name", "registration_number"})
            for row in sorted(rows, key=lambda row: row.id)
        ],
    }
    return hashlib.sha256(json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select

from backend.app.admissions.models import Application, Student
from backend.app.teaching.models import Registration
from backend.app.timetable.corrections import effective_mark
from backend.app.timetable.models import Attendance, TeachingSession
from backend.app.timetable.schemas import Mark


def finalized_counts(offering_id):
    mark = effective_mark()
    return (
        select(
            Attendance.student_id,
            *(func.count().filter(mark == value).label(value.value) for value in Mark),
        )
        .join(TeachingSession, TeachingSession.id == Attendance.session_id)
        .where(TeachingSession.offering_id == offering_id, TeachingSession.finalized_at.is_not(None))
        .group_by(Attendance.student_id)
        .subquery()
    )


def student_counts(group_id, institution_id, source):
    return (
        select(
            Student.id,
            Student.registration_number,
            Application.applicant_name.label("name"),
            *(func.coalesce(source.c[mark.value], 0).label(mark.value) for mark in Mark),
        )
        .select_from(Student)
        .join(
            Application,
            (Application.id == Student.application_id)
            & (Application.group_id == Student.group_id)
            & (Application.institution_id == Student.institution_id),
        )
        .where(Student.group_id == group_id, Student.institution_id == institution_id)
        .order_by(Student.registration_number, Student.id)
    )


def totals(session, offering_id, group_id, institution_id, offset):
    source = finalized_counts(offering_id)
    rows = (
        session.execute(
            student_counts(group_id, institution_id, source)
            .join(source, source.c.student_id == Student.id)
            .offset(offset)
            .limit(26)
        )
        .mappings()
        .all()
    )
    return {"items": rows[:25], "has_more": len(rows) > 25}


def attendance_fraction(counts, policy):
    attended = counts["present"] + (counts["late"] if policy.late_as_present else 0)
    total = counts["present"] + counts["late"] + counts["absent"]
    if policy.excused_in_total:
        total += counts["excused"]
    return attended, total


def report_item(row, policy):
    item = dict(row)
    withdrawn = item.pop("withdrawn_at")
    rate = None
    status = "withdrawn" if withdrawn else "unconfigured"
    if policy is not None:
        attended, total = attendance_fraction(item, policy)
        if total:
            rate = (Decimal(attended * 100) / total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if not withdrawn:
            if not total:
                status = "no_sessions"
            else:
                meets_threshold = attended * 100 >= policy.minimum_percent * total
                status = "eligible" if meets_threshold else "shortage"
    return item | {"rate_percent": rate, "status": status}


def eligibility(session, offering_id, group_id, institution_id, policy, offset, shortages_only):
    if shortages_only and policy is None:
        return {"items": [], "has_more": False}
    source = finalized_counts(offering_id)
    query = (
        student_counts(group_id, institution_id, source)
        .add_columns(Registration.withdrawn_at)
        .join(
            Registration, (Registration.student_id == Student.id) & (Registration.offering_id == offering_id)
        )
        .outerjoin(source, source.c.student_id == Student.id)
    )
    if shortages_only:
        attended, total = attendance_fraction(
            {value.value: func.coalesce(source.c[value.value], 0) for value in Mark}, policy
        )
        # Integer hundredths keep the boundary identical on SQLite and PostgreSQL.
        query = query.where(
            Registration.withdrawn_at.is_(None),
            total > 0,
            attended * 10000 < int(policy.minimum_percent * 100) * total,
        )
    rows = session.execute(query.offset(offset).limit(26)).mappings().all()
    return {"items": [report_item(row, policy) for row in rows[:25]], "has_more": len(rows) > 25}

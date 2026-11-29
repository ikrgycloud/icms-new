from sqlalchemy import case, func, select

from backend.app.admissions.models import Student
from backend.app.graduation.models import Graduation
from backend.app.standing.models import StandingChange

TRANSITIONS = {
    "detain": ({"active"}, "detained"),
    "suspend": ({"active", "detained"}, "suspended"),
    "reinstate": ({"detained", "suspended"}, "active"),
    "record_absconded": ({"active", "detained"}, "absconded"),
    "discontinue": ({"active", "detained", "suspended", "absconded", "expired"}, "discontinued"),
    "expire": ({"active", "detained", "suspended"}, "expired"),
    "readmit": ({"absconded", "discontinued", "expired"}, "active"),
}
REGISTERABLE = ("active", "detained")


def latest_change(student_id):
    return (
        select(StandingChange)
        .where(StandingChange.student_id == student_id, StandingChange.applied_version.is_not(None))
        .order_by(StandingChange.applied_version.desc())
        .limit(1)
    )


def current_standing():
    query = latest_change(Student.id).with_only_columns(StandingChange.target_status).correlate(Student)
    award = graduation_award(Student.id).correlate(Student)
    return case((award.exists(), "graduated"), else_=func.coalesce(query.scalar_subquery(), "active"))


def graduation_award(student_id):
    return select(Graduation.id).where(Graduation.student_id == student_id, Graduation.awarded_at.is_not(None))


def standing_version(session, student_id):
    row = session.scalar(latest_change(student_id))
    if session.scalar(graduation_award(student_id)):
        return "graduated", row.applied_version if row else 0
    return (row.target_status, row.applied_version) if row else ("active", 0)

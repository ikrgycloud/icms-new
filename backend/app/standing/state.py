from sqlalchemy import func, select

from backend.app.admissions.models import Student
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
    return func.coalesce(query.scalar_subquery(), "active")


def standing_version(session, student_id):
    row = session.scalar(latest_change(student_id))
    return (row.target_status, row.applied_version) if row else ("active", 0)

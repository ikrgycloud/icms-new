from sqlalchemy import func, select

from backend.app.admissions.models import Student
from backend.app.progression.models import CurrentPlacement


def effective_section_id():
    updated = (
        select(CurrentPlacement.section_id)
        .where(CurrentPlacement.student_id == Student.id)
        .correlate(Student)
        .scalar_subquery()
    )
    return func.coalesce(updated, Student.initial_section_id)

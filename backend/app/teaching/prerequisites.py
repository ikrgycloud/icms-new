from collections import defaultdict, deque

from fastapi import HTTPException
from sqlalchemy import CheckConstraint, ForeignKeyConstraint, String, select
from sqlalchemy.orm import Mapped, aliased, mapped_column

from backend.app.admissions.models import Student
from backend.app.assessments.course_models import CourseResult, CourseResultBatch
from backend.app.core.database import Base
from backend.app.teaching.equivalencies import CurriculumEquivalency
from backend.app.teaching.models import CurriculumCourse, Offering


class CurriculumPrerequisite(Base):
    __tablename__ = "curriculum_prerequisites"
    __table_args__ = (
        ForeignKeyConstraint(
            ["curriculum_id", "course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        ForeignKeyConstraint(
            ["curriculum_id", "prerequisite_course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        CheckConstraint("course_id <> prerequisite_course_id"),
    )

    curriculum_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    prerequisite_course_id: Mapped[str] = mapped_column(String(36), primary_key=True)


def prerequisite_edges(selections):
    chosen = {item.course_id for item in selections}
    edges = []
    remaining = {item.course_id: 0 for item in selections}
    dependents = defaultdict(list)
    for item in selections:
        requested = item.prerequisite_course_ids
        if len(set(requested)) != len(requested):
            raise HTTPException(422, "List each prerequisite only once for a course")
        if item.course_id in requested or not set(requested) <= chosen:
            raise HTTPException(422, "Choose prerequisites from the other courses in this curriculum")
        remaining[item.course_id] = len(requested)
        for required in requested:
            edges.append((item.course_id, required))
            dependents[required].append(item.course_id)
    ready = deque(key for key, count in remaining.items() if count == 0)
    completed = 0
    while ready:
        course = ready.popleft()
        completed += 1
        for dependent in dependents[course]:
            remaining[dependent] -= 1
            if remaining[dependent] == 0:
                ready.append(dependent)
    if completed != len(chosen):
        raise HTTPException(422, "Prerequisite rules cannot contain a cycle")
    return edges


def rules_for_curricula(session, curriculum_ids):
    snapshot = aliased(CurriculumCourse)
    rows = session.execute(
        select(
            CurriculumPrerequisite.curriculum_id,
            CurriculumPrerequisite.course_id,
            CurriculumPrerequisite.prerequisite_course_id,
            snapshot.code,
            snapshot.name,
        )
        .join(
            snapshot,
            (snapshot.curriculum_id == CurriculumPrerequisite.curriculum_id)
            & (snapshot.course_id == CurriculumPrerequisite.prerequisite_course_id),
        )
        .where(CurriculumPrerequisite.curriculum_id.in_(curriculum_ids))
        .order_by(CurriculumPrerequisite.course_id, snapshot.code, snapshot.course_id)
    )
    result = defaultdict(list)
    for curriculum_id, course, required, code, name in rows:
        result[curriculum_id].append(
            {
                "course_id": course,
                "prerequisite_course_id": required,
                "prerequisite_code": code,
                "prerequisite_name": name,
            }
        )
    return result


def missing_prerequisites(offering, student_id, group_id, institution_id):
    earlier = aliased(Offering)
    passed = (
        select(earlier.course_id)
        .select_from(CourseResult)
        .join(CourseResultBatch, CourseResultBatch.id == CourseResult.batch_id)
        .join(earlier, earlier.id == CourseResult.offering_id)
        .where(
            CourseResult.student_id == student_id,
            CourseResult.outcome == "passed",
            CourseResultBatch.published_at.is_not(None),
            CourseResultBatch.group_id == group_id,
            CourseResultBatch.institution_id == institution_id,
        )
        .correlate(Student)
    )
    equivalent_pass = (
        select(CurriculumEquivalency.source_course_id)
        .where(
            CurriculumEquivalency.curriculum_id == offering.curriculum_id,
            CurriculumEquivalency.target_course_id == CurriculumPrerequisite.prerequisite_course_id,
            CurriculumEquivalency.source_course_id.in_(passed),
        )
        .correlate(CurriculumPrerequisite)
        .exists()
    )
    return (
        select(CurriculumCourse.code)
        .select_from(CurriculumPrerequisite)
        .join(
            CurriculumCourse,
            (CurriculumCourse.curriculum_id == CurriculumPrerequisite.curriculum_id)
            & (CurriculumCourse.course_id == CurriculumPrerequisite.prerequisite_course_id),
        )
        .where(
            CurriculumPrerequisite.curriculum_id == offering.curriculum_id,
            CurriculumPrerequisite.course_id == offering.course_id,
            CurriculumPrerequisite.prerequisite_course_id.not_in(passed),
            ~equivalent_pass,
        )
        .correlate(Student)
    )

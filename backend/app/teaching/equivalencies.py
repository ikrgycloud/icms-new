from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, String, select
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.academics.models import Course
from backend.app.core.database import Base
from backend.app.directory.catalog import Kind, ancestry, path_query, scope_filter
from backend.app.directory.models import Institution, Program
from backend.app.teaching.schemas import EquivalencyView
from backend.app.teaching.scope import path_member


class CurriculumEquivalency(Base):
    __tablename__ = "curriculum_course_equivalencies"
    __table_args__ = (
        ForeignKeyConstraint(
            ["curriculum_id", "target_course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        CheckConstraint("source_course_id <> target_course_id"),
    )

    curriculum_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_course_id: Mapped[str] = mapped_column(ForeignKey("courses.id"), primary_key=True)
    target_course_id: Mapped[str] = mapped_column(String(36))
    source_code: Mapped[str] = mapped_column(String(30))
    source_name: Mapped[str] = mapped_column(String(200))
    source_program: Mapped[str] = mapped_column(String(200))


def equivalency_catalog(path, access):
    institution = path_member(path, Institution)
    query = path_query(Kind.COURSE, institution.group_id).where(Institution.id == institution.id)
    if access.scope_kind not in ancestry(Kind.COURSE):
        return query.where(Course.program_id == path_member(path, Program).id)
    return scope_filter(query, Kind.COURSE, access.scope_kind, access.scope_id)


def equivalencies_to_publish(session, path, access, curriculum_id, selected, requested):
    targets = {item.source_course_id: item.target_course_id for item in requested}
    if len(targets) != len(requested):
        raise HTTPException(422, "A prior course can satisfy only one course in this curriculum")
    if set(targets) & selected.keys() or not set(targets.values()) <= selected.keys():
        raise HTTPException(
            422, "Choose a prior course outside this version and a target in the published curriculum"
        )
    source_rows = session.execute(equivalency_catalog(path, access).where(Course.id.in_(targets))).all()
    if len(source_rows) != len(requested):
        raise HTTPException(422, "Choose an accessible prior course from the same institution")
    return [
        CurriculumEquivalency(
            curriculum_id=curriculum_id,
            source_course_id=course.id,
            target_course_id=targets[course.id],
            source_code=course.code,
            source_name=course.name,
            source_program=program.name,
        )
        for course, program, *_ in source_rows
    ]


def equivalencies_for_curricula(session, curriculum_ids):
    rows = session.scalars(
        select(CurriculumEquivalency)
        .where(CurriculumEquivalency.curriculum_id.in_(curriculum_ids))
        .order_by(
            CurriculumEquivalency.target_course_id,
            CurriculumEquivalency.source_code,
            CurriculumEquivalency.source_course_id,
        )
    )
    result = defaultdict(list)
    for row in rows:
        result[row.curriculum_id].append(EquivalencyView.model_validate(row))
    return result

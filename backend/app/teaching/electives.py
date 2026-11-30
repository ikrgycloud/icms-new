from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, aliased, mapped_column

from backend.app.admissions.models import Student
from backend.app.core.database import Base, uid
from backend.app.teaching.models import Offering, Registration
from backend.app.teaching.schemas import ElectiveBasketSummary, ElectiveBasketView


class ElectiveBasket(Base):
    __tablename__ = "elective_baskets"
    __table_args__ = (
        UniqueConstraint("curriculum_id", "id"),
        UniqueConstraint("curriculum_id", "name"),
        CheckConstraint("course_count BETWEEN 2 AND 200"),
        CheckConstraint("minimum_passes BETWEEN 1 AND course_count"),
        CheckConstraint("maximum_per_section BETWEEN 1 AND course_count"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    curriculum_id: Mapped[str] = mapped_column(ForeignKey("curricula.id"))
    name: Mapped[str] = mapped_column(String(100))
    minimum_passes: Mapped[int] = mapped_column()
    maximum_per_section: Mapped[int] = mapped_column()
    course_count: Mapped[int] = mapped_column()


class ElectiveBasketCourse(Base):
    __tablename__ = "elective_basket_courses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["curriculum_id", "course_id"],
            ["curriculum_courses.curriculum_id", "curriculum_courses.course_id"],
        ),
        ForeignKeyConstraint(
            ["curriculum_id", "basket_id"], ["elective_baskets.curriculum_id", "elective_baskets.id"]
        ),
    )

    curriculum_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    basket_id: Mapped[str] = mapped_column(String(36), index=True)


def validate_baskets(selections, baskets):
    electives = {course_id for course_id, required in selections.items() if not required}
    assigned = set()
    names = set()
    for basket in baskets:
        key = basket.name.casefold()
        courses = set(basket.course_ids)
        if key in names:
            raise HTTPException(422, "Each elective basket needs a unique name")
        if len(courses) != len(basket.course_ids) or not courses <= electives or courses & assigned:
            raise HTTPException(422, "Assign each elective course to at most one basket")
        if max(basket.minimum_passes, basket.maximum_per_section) > len(courses):
            raise HTTPException(422, "Each elective choice limit must fit the courses in its basket")
        names.add(key)
        assigned.update(courses)


def save_baskets(session, curriculum_id, baskets):
    members = []
    for basket in baskets:
        row = ElectiveBasket(
            id=uid(),
            curriculum_id=curriculum_id,
            name=basket.name,
            minimum_passes=basket.minimum_passes,
            maximum_per_section=basket.maximum_per_section,
            course_count=len(basket.course_ids),
        )
        session.add(row)
        members.extend(
            ElectiveBasketCourse(curriculum_id=curriculum_id, course_id=course, basket_id=row.id)
            for course in basket.course_ids
        )
    session.flush()
    session.add_all(members)


def baskets_for_curricula(session, curriculum_ids):
    rows = session.execute(
        select(ElectiveBasket, ElectiveBasketCourse.course_id)
        .join(ElectiveBasketCourse, ElectiveBasketCourse.basket_id == ElectiveBasket.id)
        .where(ElectiveBasket.curriculum_id.in_(curriculum_ids))
        .order_by(ElectiveBasket.name, ElectiveBasket.id, ElectiveBasketCourse.course_id)
    )
    result = defaultdict(dict)
    for basket, course_id in rows:
        batch = result[basket.curriculum_id]
        if basket.id not in batch:
            batch[basket.id] = ElectiveBasketView.model_validate(basket)
        batch[basket.id].course_ids.append(course_id)
    return {curriculum_id: list(baskets.values()) for curriculum_id, baskets in result.items()}


def basket_for_offering(baskets, offering):
    return next(
        (
            ElectiveBasketSummary.model_validate(basket)
            for basket in baskets
            if offering.course_id in basket.course_ids
        ),
        None,
    )


def full_elective_basket(offering, student_id):
    sibling_course = aliased(ElectiveBasketCourse)
    sibling = aliased(Offering)
    count = (
        select(func.count())
        .select_from(Registration)
        .join(sibling, sibling.id == Registration.offering_id)
        .join(
            sibling_course,
            (sibling_course.curriculum_id == sibling.curriculum_id)
            & (sibling_course.course_id == sibling.course_id),
        )
        .where(
            sibling.section_id == offering.section_id,
            sibling.id != offering.id,
            sibling_course.basket_id == ElectiveBasket.id,
            Registration.student_id == student_id,
            Registration.withdrawn_at.is_(None),
        )
        .correlate(ElectiveBasket, Student)
        .scalar_subquery()
    )
    return (
        select(ElectiveBasket.name)
        .join(ElectiveBasketCourse, ElectiveBasketCourse.basket_id == ElectiveBasket.id)
        .where(
            ElectiveBasketCourse.curriculum_id == offering.curriculum_id,
            ElectiveBasketCourse.course_id == offering.course_id,
            ElectiveBasket.maximum_per_section <= count,
        )
        .correlate(Student)
    )

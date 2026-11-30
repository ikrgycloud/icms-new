from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.academics.models import Course, Regulation
from backend.app.admissions.models import Application, Student
from backend.app.core.database import iso_utc, lock_versioned, uid, utcnow
from backend.app.directory.catalog import Kind, require_active
from backend.app.directory.models import Program
from backend.app.identity.permissions import Permission
from backend.app.progression.placement import effective_section_id
from backend.app.standing.state import REGISTERABLE, standing_version
from backend.app.teaching.electives import (
    basket_for_offering,
    baskets_for_curricula,
    full_elective_basket,
    save_baskets,
    validate_baskets,
)
from backend.app.teaching.equivalencies import equivalencies_for_curricula, equivalencies_to_publish
from backend.app.teaching.models import Curriculum, CurriculumCourse, Offering, Registration
from backend.app.teaching.prerequisites import (
    CurriculumPrerequisite,
    missing_prerequisites,
    prerequisite_edges,
    rules_for_curricula,
)
from backend.app.teaching.schemas import CurriculumView, OfferingView, RegistrationView
from backend.app.teaching.scope import authorized_path, path_member


def curriculum_view(curriculum, courses, prerequisites, baskets, equivalencies):
    return CurriculumView(
        id=curriculum.id,
        regulation_id=curriculum.regulation_id,
        title=curriculum.title,
        version=curriculum.version,
        published_at=iso_utc(curriculum.published_at),
        courses=courses,
        prerequisites=prerequisites,
        elective_baskets=baskets,
        equivalencies=equivalencies,
    )


def curricula_for(session, regulation_id, offset=0):
    rows = session.scalars(
        select(Curriculum)
        .where(Curriculum.regulation_id == regulation_id)
        .order_by(Curriculum.version.desc())
        .offset(offset)
        .limit(26)
    ).all()
    revisions = rows[:25]
    entries = {item.id: [] for item in revisions}
    rules = rules_for_curricula(session, entries) if entries else {}
    baskets = baskets_for_curricula(session, entries) if entries else {}
    equivalencies = equivalencies_for_curricula(session, entries) if entries else {}
    if entries:
        for course in session.scalars(
            select(CurriculumCourse)
            .where(CurriculumCourse.curriculum_id.in_(entries))
            .order_by(CurriculumCourse.code, CurriculumCourse.course_id)
        ):
            entries[course.curriculum_id].append(course)
    return {
        "items": [
            curriculum_view(
                item,
                entries[item.id],
                rules.get(item.id, []),
                baskets.get(item.id, []),
                equivalencies.get(item.id, []),
            )
            for item in revisions
        ],
        "has_more": len(rows) > len(revisions),
    }


def publish_curriculum(session, path, body, actor):
    regulation = path[0]
    lock_versioned(session, regulation)
    require_active(path)
    latest = session.scalar(
        select(func.max(Curriculum.version)).where(Curriculum.regulation_id == regulation.id)
    )
    if body.expected_version != (latest or 0):
        raise HTTPException(
            409, "Another curriculum version was published. Refresh this regulation and try again"
        )
    selected = {item.course_id: item.required for item in body.courses}
    if len(selected) != len(body.courses):
        raise HTTPException(422, "Select each course only once")
    edges = prerequisite_edges(body.courses)
    validate_baskets(selected, body.elective_baskets)
    program = path_member(path, Program)
    courses = session.scalars(
        select(Course)
        .where(Course.program_id == program.id, Course.active.is_(True), Course.id.in_(selected))
        .order_by(Course.code, Course.id)
    ).all()
    if len(courses) != len(selected):
        raise HTTPException(422, "Use active courses from this regulation's program")
    curriculum = Curriculum(
        id=uid(),
        regulation_id=regulation.id,
        title=body.title,
        version=(latest or 0) + 1,
        course_count=len(courses),
        prerequisite_count=len(edges),
        basket_count=len(body.elective_baskets),
        equivalency_count=len(body.equivalencies),
        published_by=actor.user.id,
    )
    equivalents = (
        equivalencies_to_publish(session, path, actor.access, curriculum.id, selected, body.equivalencies)
        if body.equivalencies
        else []
    )
    session.add(curriculum)
    session.flush()
    snapshots = [
        CurriculumCourse(
            curriculum_id=curriculum.id,
            course_id=course.id,
            code=course.code,
            name=course.name,
            credits=course.credits,
            required=selected[course.id],
        )
        for course in courses
    ]
    session.add_all(snapshots)
    if edges or equivalents:
        session.flush()
    if edges:
        session.add_all(
            [
                CurriculumPrerequisite(
                    curriculum_id=curriculum.id, course_id=course, prerequisite_course_id=required
                )
                for course, required in edges
            ]
        )
    if body.elective_baskets:
        save_baskets(session, curriculum.id, body.elective_baskets)
    session.add_all(equivalents)
    return curriculum, snapshots


def selected_course(session, path, curriculum_id, course_id):
    regulation = path_member(path, Regulation)
    snapshot = session.scalar(
        select(CurriculumCourse)
        .join(Curriculum, Curriculum.id == CurriculumCourse.curriculum_id)
        .join(Course, Course.id == CurriculumCourse.course_id)
        .where(
            Curriculum.regulation_id == regulation.id,
            CurriculumCourse.curriculum_id == curriculum_id,
            CurriculumCourse.course_id == course_id,
            Course.active.is_(True),
        )
    )
    if not snapshot:
        raise HTTPException(422, "Choose an active course from this section's curriculum")
    return snapshot


def lock_offering(session, offering):
    # Both capacity edits and roster mutations serialize through this row.
    lock_versioned(session, offering)


def offering_context(
    session, actor, group_id, offering_id, permission: Permission, *, active=False, lock=False
):
    actor.require(group_id, permission)
    row = session.get(Offering, offering_id)
    if row is None:
        raise HTTPException(404, "Course offering not found")
    path = authorized_path(session, actor, group_id, Kind.SECTION, row.section_id, permission, active=active)
    if lock:
        lock_offering(session, row)
    return row, path


def registered_count(offering_id):
    return (
        select(func.count())
        .select_from(Registration)
        .where(Registration.offering_id == offering_id, Registration.withdrawn_at.is_(None))
    )


def offering_view(row, snapshot, count, rules, baskets, equivalencies):
    prerequisites = [rule for rule in rules if rule["course_id"] == row.course_id]
    required = {rule["prerequisite_course_id"] for rule in prerequisites}
    return OfferingView(
        id=row.id,
        section_id=row.section_id,
        curriculum_id=row.curriculum_id,
        course=snapshot,
        version=row.version,
        capacity=row.capacity,
        registered_count=count,
        registration_open=row.registration_open,
        prerequisites=prerequisites,
        elective_basket=basket_for_offering(baskets, row),
        equivalencies=[rule for rule in equivalencies if rule.target_course_id in required],
    )


def offering_details(session, row, snapshot, count):
    rules = rules_for_curricula(session, [row.curriculum_id])
    baskets = baskets_for_curricula(session, [row.curriculum_id])
    equivalents = equivalencies_for_curricula(session, [row.curriculum_id])
    return offering_view(
        row,
        snapshot,
        count,
        rules.get(row.curriculum_id, []),
        baskets.get(row.curriculum_id, []),
        equivalents.get(row.curriculum_id, []),
    )


def offerings_for(session, section_id, offset=0):
    rows = session.execute(
        select(Offering, CurriculumCourse, registered_count(Offering.id).scalar_subquery())
        .join(
            CurriculumCourse,
            (CurriculumCourse.curriculum_id == Offering.curriculum_id)
            & (CurriculumCourse.course_id == Offering.course_id),
        )
        .where(Offering.section_id == section_id)
        .order_by(CurriculumCourse.code, Offering.id)
        .offset(offset)
        .limit(26)
    ).all()
    page = rows[:25]
    versions = {row[0].curriculum_id for row in page}
    rules = rules_for_curricula(session, versions) if versions else {}
    baskets = baskets_for_curricula(session, versions) if versions else {}
    equivalents = equivalencies_for_curricula(session, versions) if versions else {}
    return {
        "items": [
            offering_view(
                *row,
                rules.get(row[0].curriculum_id, []),
                baskets.get(row[0].curriculum_id, []),
                equivalents.get(row[0].curriculum_id, []),
            )
            for row in page
        ],
        "has_more": len(rows) > 25,
    }


def student_query(group_id, inst_id, section_id=None):
    query = (
        select(Student, Application.applicant_name)
        .join(
            Application,
            (Application.id == Student.application_id)
            & (Application.group_id == Student.group_id)
            & (Application.institution_id == Student.institution_id),
        )
        .where(
            Student.group_id == group_id,
            Student.institution_id == inst_id,
        )
    )
    return query.where(effective_section_id() == section_id) if section_id is not None else query


def registration_view(registration, student, name):
    return RegistrationView(
        id=student.id,
        name=name,
        registration_number=student.registration_number,
        registered_at=iso_utc(registration.registered_at),
        withdrawn_at=iso_utc(registration.withdrawn_at) if registration.withdrawn_at else None,
    )


def change_registration(session, offering, student, registered):
    row = session.get(Registration, (offering.id, student.id))
    if not registered:
        if row is None:
            raise HTTPException(404, "This student has no registration to withdraw")
        if row.withdrawn_at is not None:
            return row, False
        row.withdrawn_at = utcnow()
        return row, True

    if row and row.withdrawn_at is None:
        return row, False
    if standing_version(session, student.id)[0] not in REGISTERABLE:
        raise HTTPException(409, "The student's academic standing blocks course registration")
    if not offering.registration_open:
        raise HTTPException(409, "Registration is closed for this course offering")
    missing = session.scalars(
        missing_prerequisites(offering, student.id, student.group_id, student.institution_id).order_by(
            CurriculumCourse.code
        )
    ).all()
    if missing:
        raise HTTPException(409, f"Published passing results are required for {', '.join(missing)}")
    basket = session.scalar(full_elective_basket(offering, student.id))
    if basket:
        raise HTTPException(409, f"The student reached the choice limit for {basket} in this section")
    if session.scalar(registered_count(offering.id)) >= offering.capacity:
        raise HTTPException(409, "This course offering has no available seats")
    if not row:
        row = Registration(offering_id=offering.id, student_id=student.id, registered_at=utcnow())
        session.add(row)
    else:
        row.registered_at = utcnow()
        row.withdrawn_at = None
    return row, True

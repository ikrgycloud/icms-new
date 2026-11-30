from dataclasses import dataclass
from enum import StrEnum

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.academics.models import AcademicYear, Course, Regulation, Section, Semester
from backend.app.directory.models import Campus, Department, Group, Institution, Program, Room, School


class Kind(StrEnum):
    GROUP = "group"
    INSTITUTION = "institution"
    CAMPUS = "campus"
    ROOM = "room"
    SCHOOL = "school"
    DEPARTMENT = "department"
    PROGRAM = "program"
    REGULATION = "regulation"
    YEAR = "academic-year"
    SEMESTER = "semester"
    SECTION = "section"
    COURSE = "course"


@dataclass(frozen=True)
class Registry:
    model: type
    parent: Kind | None
    parent_column: str | None
    extras: tuple[str, ...] = ()


CATALOG = {
    Kind.GROUP: Registry(Group, None, None),
    Kind.INSTITUTION: Registry(Institution, Kind.GROUP, "group_id", ("category", "city")),
    Kind.CAMPUS: Registry(Campus, Kind.INSTITUTION, "institution_id", ("city",)),
    Kind.ROOM: Registry(Room, Kind.CAMPUS, "campus_id", ("room_kind", "room_capacity")),
    Kind.SCHOOL: Registry(School, Kind.CAMPUS, "campus_id"),
    Kind.DEPARTMENT: Registry(Department, Kind.CAMPUS, "campus_id", ("school_id",)),
    Kind.PROGRAM: Registry(Program, Kind.DEPARTMENT, "department_id"),
    Kind.REGULATION: Registry(Regulation, Kind.PROGRAM, "program_id"),
    Kind.YEAR: Registry(AcademicYear, Kind.REGULATION, "regulation_id", ("starts_on", "ends_on")),
    Kind.SEMESTER: Registry(Semester, Kind.YEAR, "academic_year_id", ("starts_on", "ends_on")),
    Kind.SECTION: Registry(Section, Kind.SEMESTER, "semester_id"),
    Kind.COURSE: Registry(Course, Kind.PROGRAM, "program_id", ("code", "credits")),
}


def ancestry(kind: Kind) -> list[Kind]:
    path = [kind]
    while CATALOG[path[-1]].parent:
        path.append(CATALOG[path[-1]].parent)
    return path


def path_query(kind: Kind, group_id: str):
    path = ancestry(kind)
    model = CATALOG[kind].model
    query = select(*(CATALOG[node].model for node in path)).select_from(model)
    for child, parent in zip(path, path[1:]):
        spec = CATALOG[child]
        model_parent = CATALOG[parent].model
        query = query.join(model_parent, getattr(spec.model, spec.parent_column) == model_parent.id)
    return query.where(Group.id == group_id)


def lookup(session: Session, kind: Kind, group_id: str, record_id: str):
    row = session.execute(path_query(kind, group_id).where(CATALOG[kind].model.id == record_id)).first()
    if not row:
        raise HTTPException(404, "Organization record not found")
    return row


def authorize_path(path, scope_kind: Kind, scope_id: str) -> None:
    if not any(isinstance(node, CATALOG[scope_kind].model) and node.id == scope_id for node in path):
        raise HTTPException(404, "Organization record not found")


def require_active(path) -> None:
    if any(not node.active for node in path):
        raise HTTPException(409, "An organization in this hierarchy is suspended")


def scope_filter(query, kind: Kind, scope_kind: Kind, scope_id: str):
    if scope_kind not in ancestry(kind):
        raise HTTPException(404, "Organization record not found")
    return query.where(CATALOG[scope_kind].model.id == scope_id)

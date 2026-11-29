from fastapi import HTTPException
from sqlalchemy import or_

from backend.app.academics.capacity import SectionCapacity, allocated_students, ensure_seats
from backend.app.academics.models import AcademicYear, Section
from backend.app.core.database import lock_versioned
from backend.app.directory.catalog import CATALOG, Kind, ancestry, lookup, path_query, require_active
from backend.app.directory.models import Institution, Program


def active_section_choices(session, group_id: str, institution_id: str, query: str):
    assigned = allocated_students(Section.id, group_id).correlate(Section).scalar_subquery()
    statement = (
        path_query(Kind.SECTION, group_id)
        .outerjoin(
            SectionCapacity,
            (SectionCapacity.section_id == Section.id) & (SectionCapacity.group_id == group_id),
        )
        .where(
            Institution.id == institution_id,
            or_(SectionCapacity.capacity.is_(None), assigned < SectionCapacity.capacity),
            *(CATALOG[node].model.active.is_(True) for node in ancestry(Kind.SECTION)),
            or_(
                Section.name.icontains(query, autoescape=True),
                Program.name.icontains(query, autoescape=True),
                AcademicYear.name.icontains(query, autoescape=True),
            ),
        )
    )
    return [
        {"id": section[0].id, "name": " · ".join(node.name for node in section[:-1])}
        for section in session.execute(statement.order_by(Section.name, Section.id).limit(100))
    ]


def section_for_enrollment(session, group_id, institution_id, section_id):
    if not section_id:
        return None
    path = lookup(session, Kind.SECTION, group_id, section_id)
    if not any(isinstance(node, Institution) and node.id == institution_id for node in path):
        raise HTTPException(404, "Section not found in this institution")
    lock_versioned(session, path[0])
    require_active(path)
    ensure_seats(session, section_id, group_id)
    return path[0]

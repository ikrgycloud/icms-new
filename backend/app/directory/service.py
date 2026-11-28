from fastapi import HTTPException
from sqlalchemy import func, update

from backend.app.directory.catalog import CATALOG, Kind, lookup, require_active
from backend.app.directory.models import Campus, Institution


def to_item(path):
    node = path[0]
    parent = path[1] if len(path) > 1 else None
    return {
        "id": node.id,
        "name": node.name,
        "active": node.active,
        "version": node.version,
        "parent_id": parent.id if parent else None,
        "parent_name": parent.name if parent else None,
        "institution_id": institution_id(path),
        "campus_id": next((item.id for item in path if isinstance(item, Campus)), None),
        "category": getattr(node, "category", None),
        "city": getattr(node, "city", None),
        "school_id": getattr(node, "school_id", None),
    }


def institution_id(path):
    return next((item.id for item in path if isinstance(item, Institution)), None)


def validates_fields(session, kind: Kind, group_id: str, parent_id: str | None, values: dict):
    if not values.keys() <= {"name", "active", *CATALOG[kind].extras}:
        raise HTTPException(422, "Some fields do not apply to this organization type")
    if school_id := values.get("school_id"):
        school_path = lookup(session, Kind.SCHOOL, group_id, school_id)
        if school_path[1].id != parent_id:
            raise HTTPException(404, "School not found on this campus")
        require_active(school_path)


def versioned_update(session, model, record_id: str, version: int, changes: dict):
    result = session.scalar(
        update(model)
        .where(model.id == record_id, model.version == version)
        .values(version=model.version + 1, **changes)
        .returning(model.id)
        .execution_options(synchronize_session=False)
    )
    if not result:
        raise HTTPException(409, "This record changed. Reload it and try again")


def page(session, query, model, offset: int, limit: int, descending: bool):
    total = session.scalar(query.with_only_columns(func.count(), maintain_column_froms=True))
    sort = model.name.desc() if descending else model.name.asc()
    return {
        "items": [
            to_item(row)
            for row in session.execute(query.order_by(sort, model.id).offset(offset).limit(limit))
        ],
        "total": total,
    }

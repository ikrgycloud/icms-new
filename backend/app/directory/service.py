from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, update

from backend.app.academics.policies import validate_window
from backend.app.directory.catalog import CATALOG, Kind, lookup, require_active
from backend.app.directory.models import Campus, Institution


def to_item(path):
    node = path[0]
    parent = path[1] if len(path) > 1 else None
    return {
        "id": node.id,
        "name": node.name,
        "active": node.active,
        "effective_active": all(item.active for item in path),
        "version": node.version,
        "parent_id": parent.id if parent else None,
        "parent_name": parent.name if parent else None,
        "ancestor_names": [item.name for item in path[1:-1]],
        "institution_id": institution_id(path),
        "campus_id": next((item.id for item in path if isinstance(item, Campus)), None),
        "category": getattr(node, "category", None),
        "city": getattr(node, "city", None),
        "school_id": getattr(node, "school_id", None),
        "starts_on": getattr(node, "starts_on", None),
        "ends_on": getattr(node, "ends_on", None),
        "code": getattr(node, "code", None),
        "credits": getattr(node, "credits", None),
    }


def institution_id(path):
    return next((item.id for item in path if isinstance(item, Institution)), None)


def validates_fields(session, kind: Kind, group_id: str, parent, values: dict, *, current=None):
    if not values.keys() <= {"name", "active", *CATALOG[kind].extras}:
        raise HTTPException(422, "Some fields do not apply to this organization type")
    if school_id := values.get("school_id"):
        school_path = lookup(session, Kind.SCHOOL, group_id, school_id)
        if school_path[1].id != parent[0].id:
            raise HTTPException(404, "School not found on this campus")
        require_active(school_path)
    if kind in {Kind.YEAR, Kind.SEMESTER}:
        validate_window(session, values, current, parent[0] if kind == Kind.SEMESTER else None)
    if kind == Kind.COURSE:
        code = values.get("code", current.code if current else None)
        credits = values.get("credits", current.credits if current else None)
        if code is None or credits is None:
            raise HTTPException(422, "A course code and credit value are required")
        if "code" in values:
            values["code"] = code.upper()


def audit_values(values: dict) -> dict:
    return {
        key: value.isoformat()
        if isinstance(value, date)
        else str(value)
        if isinstance(value, Decimal)
        else value
        for key, value in values.items()
    }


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

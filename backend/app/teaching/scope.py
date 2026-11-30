from sqlalchemy import or_

from backend.app.core.database import lock_versioned
from backend.app.directory.catalog import (
    CATALOG,
    authorize_path,
    lookup,
    path_query,
    require_active,
    scope_filter,
)
from backend.app.directory.models import Institution, Program
from backend.app.identity.permissions import Permission


def authorized_path(session, actor, group_id, kind, record_id, permission: Permission, *, active=False):
    access = actor.require(group_id, permission)
    path = lookup(session, kind, group_id, record_id)
    authorize_path(path, access.scope_kind, access.scope_id)
    if active:
        require_active(path)
    return path


def path_member(path, model):
    return next(node for node in path if isinstance(node, model))


def institution_id(path):
    return path_member(path, Institution).id


def lock_institution(session, path):
    institution = path_member(path, Institution)
    lock_versioned(session, institution)
    return institution


def academic_choices(session, actor, group_id, kind, term, *, permission=Permission.ACADEMIC_READ):
    access = actor.require(group_id, permission)
    spec = CATALOG[kind]
    query = scope_filter(path_query(kind, group_id), kind, access.scope_kind, access.scope_id)
    if term:
        query = query.where(
            or_(
                spec.model.name.icontains(term, autoescape=True),
                Program.name.icontains(term, autoescape=True),
                Institution.name.icontains(term, autoescape=True),
            )
        )
    rows = session.execute(query.order_by(spec.model.name, spec.model.id).limit(100))
    return [
        {
            "id": path[0].id,
            "name": " · ".join(node.name for node in path[:-1]),
            "active": all(node.active for node in path),
        }
        for path in rows
    ]

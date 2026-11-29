from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import and_, func, select

from backend.app.admissions.models import Application, Student
from backend.app.audit.models import AuditEntry
from backend.app.audit.router import audit_item
from backend.app.core.database import Database, commit, set_tenant, uid
from backend.app.directory.catalog import (
    CATALOG,
    Kind,
    ancestry,
    authorize_path,
    lookup,
    path_query,
    require_active,
    scope_filter,
)
from backend.app.directory.models import Group, Institution
from backend.app.directory.schemas import (
    DirectoryCreate,
    DirectoryUpdate,
    NameInput,
    RegistryItem,
    RegistryPage,
    Status,
)
from backend.app.directory.service import (
    audit_values,
    institution_id,
    page,
    to_item,
    validates_fields,
    versioned_update,
)
from backend.app.governance.models import Approval
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor

router = APIRouter(tags=["Organization directory"])
DIRECTORY = "/groups/{group_id}/directory/{kind}"
Offset = Annotated[int, Query(ge=0, le=100_000)]
Limit = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str, Query(max_length=200)]


@router.get("/groups", response_model=RegistryPage)
def groups(
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    status: Status | None = None,
    offset: Offset = 0,
    limit: Limit = 25,
):
    query = select(Group).where(Group.name.icontains(q, autoescape=True))
    if not actor.platform:
        query = query.where(Group.id == (actor.user.group_id if actor.access else None))
    if status:
        query = query.where(Group.active.is_(status == "active"))
    return page(session, query, Group, offset, limit, False)


@router.post("/platform/groups", status_code=201, response_model=RegistryItem)
def create_group(body: NameInput, actor: CurrentActor, session: Database, request: Request):
    actor.need_platform()
    group = Group(id=uid(), name=body.name)
    session.add(group)
    set_tenant(session, group.id)
    actor.record(session, request, group.id, "group.created", group.id, data={"name": group.name})
    commit(session)
    return to_item((group,))


@router.patch("/platform/groups/{group_id}", response_model=RegistryItem)
def update_group(
    body: DirectoryUpdate, group_id: str, actor: CurrentActor, session: Database, request: Request
):
    actor.need_platform()
    return change_record(body, group_id, Kind.GROUP, group_id, actor, session, request)


@router.get("/platform/overview")
def platform_overview(actor: CurrentActor, session: Database):
    actor.need_platform()
    total, active = session.execute(
        select(func.count(Group.id), func.count(Group.id).filter(Group.active))
    ).one()
    return {"total": total, "active": active, "suspended": total - active}


@router.get("/groups/{group_id}/overview")
def tenant_overview(group_id: str, actor: CurrentActor, session: Database):
    access = actor.tenant(group_id)
    group = lookup(session, Kind.GROUP, group_id, group_id)[0]
    result = {"group": to_item((group,)), "directory": {}, "activity": [], "operations": {}}
    if Permission.DIRECTORY_READ in access.permissions:
        for kind in (Kind.INSTITUTION, Kind.CAMPUS, Kind.SCHOOL, Kind.DEPARTMENT, Kind.PROGRAM):
            if access.scope_kind in ancestry(kind):
                query = scope_filter(path_query(kind, group_id), kind, access.scope_kind, access.scope_id)
                model = CATALOG[kind].model
                active_filter = [CATALOG[node].model.active.is_(True) for node in ancestry(kind)]
                total, active = session.execute(
                    query.with_only_columns(
                        func.count(model.id),
                        func.count(model.id).filter(*active_filter),
                        maintain_column_froms=True,
                    )
                ).one()
                result["directory"][kind] = {"total": total, "active": active}
    if access.scope_kind == Kind.GROUP and Permission.AUDIT_READ in access.permissions:
        entries = session.scalars(
            select(AuditEntry)
            .where(AuditEntry.group_id == group_id)
            .order_by(AuditEntry.sequence.desc())
            .limit(5)
        )
        result["activity"] = [audit_item(entry) for entry in entries]
    if access.scope_kind in {Kind.GROUP, Kind.INSTITUTION}:
        for label, model, permission in (
            ("approvals", Approval, Permission.APPROVAL_READ),
            ("admissions", Application, Permission.ADMISSIONS_READ),
            ("students", Student, Permission.STUDENT_READ),
        ):
            if permission in access.permissions:
                count = select(func.count(model.id)).where(model.group_id == group_id)
                if model is Approval:
                    count = count.where(Approval.status == "pending")
                if access.scope_kind == Kind.INSTITUTION:
                    count = count.where(model.institution_id == access.scope_id)
                result["operations"][label] = session.scalar(count)
    return result


@router.get(DIRECTORY, response_model=RegistryPage)
def directory(
    group_id: str,
    kind: Kind,
    actor: CurrentActor,
    session: Database,
    parent_id: str | None = None,
    institution: str | None = None,
    campus: str | None = None,
    year: str | None = None,
    q: Search = "",
    status: Status | None = None,
    offset: Offset = 0,
    limit: Limit = 25,
    descending: bool = False,
):
    access = actor.require(group_id, Permission.DIRECTORY_READ)
    if kind == Kind.GROUP:
        raise HTTPException(404, "Select an organization type below group level")
    spec = CATALOG[kind]
    query = scope_filter(path_query(kind, group_id), kind, access.scope_kind, access.scope_id)
    matches = spec.model.name.icontains(q, autoescape=True)
    if kind == Kind.COURSE:
        matches |= spec.model.code.icontains(q, autoescape=True)
    query = query.where(matches)
    if parent_id:
        query = query.where(getattr(spec.model, spec.parent_column) == parent_id)
    if institution:
        query = scope_filter(query, kind, Kind.INSTITUTION, institution)
    if campus:
        query = scope_filter(query, kind, Kind.CAMPUS, campus)
    if year:
        query = scope_filter(query, kind, Kind.YEAR, year)
    if status:
        active_path = and_(*(CATALOG[node].model.active.is_(True) for node in ancestry(kind)))
        query = query.where(active_path if status == "active" else ~active_path)
    return page(session, query, spec.model, offset, limit, descending)


@router.post(DIRECTORY, status_code=201, response_model=RegistryItem)
def create_record(
    body: DirectoryCreate,
    group_id: str,
    kind: Kind,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    access = actor.require(group_id, Permission.DIRECTORY_WRITE)
    spec = CATALOG[kind]
    if spec.parent is None:
        raise HTTPException(404, "Select an organization type below group level")
    parent_id = body.parent_id or (group_id if kind == Kind.INSTITUTION else None)
    if not parent_id:
        raise HTTPException(422, "Choose a parent organization")
    parent = lookup(session, spec.parent, group_id, parent_id)
    authorize_path(parent, access.scope_kind, access.scope_id)
    require_active(parent)
    values = body.model_dump(exclude_unset=True, exclude={"parent_id"})
    validates_fields(session, kind, group_id, parent, values)
    row = spec.model(id=uid(), **{spec.parent_column: parent_id}, **values)
    session.add(row)
    path = (row, *parent)
    actor.record(
        session,
        request,
        group_id,
        f"{kind}.created",
        row.id,
        institution_id=institution_id(path),
        data=audit_values(values),
    )
    commit(session)
    return to_item(path)


@router.patch(DIRECTORY + "/{record_id}", response_model=RegistryItem)
def update_record(
    body: DirectoryUpdate,
    group_id: str,
    kind: Kind,
    record_id: str,
    actor: CurrentActor,
    session: Database,
    request: Request,
):
    access = actor.require(group_id, Permission.DIRECTORY_WRITE)
    if kind == Kind.GROUP:
        raise HTTPException(403, "Platform administration is required")
    path = lookup(session, kind, group_id, record_id)
    authorize_path(path, access.scope_kind, access.scope_id)
    # Only a role above an organization may suspend or reactivate it.
    if "active" in body.model_fields_set and access.scope_kind == kind and access.scope_id == record_id:
        raise HTTPException(403, "An administrator above this organization must change its status")
    return change_record(body, group_id, kind, record_id, actor, session, request, path)


def change_record(body, group_id, kind, record_id, actor, session, request, path=None):
    path = path if path is not None else lookup(session, kind, group_id, record_id)
    require_active(path[1:])
    values = body.model_dump(exclude_unset=True, exclude={"version"})
    validates_fields(session, kind, group_id, path[1:], values, current=path[0])
    if path[0].version != body.version:
        raise HTTPException(409, "This record changed. Reload it and try again")
    before = {field: getattr(path[0], field) for field in values}
    versioned_update(session, CATALOG[kind].model, record_id, body.version, values)
    # Access to this stream is derived from the already checked platform or tenant role.
    set_tenant(session, group_id)
    actor.record(
        session,
        request,
        group_id,
        f"{kind}.updated",
        record_id,
        institution_id=institution_id(path),
        data={"before": audit_values(before), "after": audit_values(values)},
    )
    result = to_item(path) | values | {"version": body.version + 1}
    if "active" in values:
        result["effective_active"] = values["active"] and all(node.active for node in path[1:])
    commit(session)
    return result


@router.get("/groups/{group_id}/institution-choices")
def institution_choices(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    q: Search = "",
    offset: Offset = 0,
    limit: Limit = 100,
):
    access = actor.tenant(group_id)
    allowed = {
        Permission.DIRECTORY_READ,
        Permission.APPROVAL_READ,
        Permission.APPROVAL_SUBMIT,
        Permission.ADMISSIONS_READ,
        Permission.ADMISSIONS_WRITE,
        Permission.STUDENT_READ,
        Permission.ALUMNI_READ,
    }
    if not access.permissions & allowed or access.scope_kind not in {Kind.GROUP, Kind.INSTITUTION}:
        raise HTTPException(403, "An institution or group role is required")
    query = select(Institution.id, Institution.name).where(
        Institution.group_id == group_id,
        Institution.active.is_(True),
        Institution.name.icontains(q, autoescape=True),
    )
    if access.scope_kind == Kind.INSTITUTION:
        query = query.where(Institution.id == access.scope_id)
    return [
        dict(row._mapping)
        for row in session.execute(query.order_by(Institution.name).offset(offset).limit(limit))
    ]

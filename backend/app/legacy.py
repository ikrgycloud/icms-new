"""Compatibility routes for local automation using the original API."""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from backend.app.audit.models import LegacyAudit
from backend.app.audit.service import record
from backend.app.core.database import Database, commit, set_tenant, uid
from backend.app.directory.catalog import CATALOG, Kind, lookup
from backend.app.directory.models import Group, Institution
from backend.app.directory.schemas import NameInput
from backend.app.directory.service import institution_id
from backend.app.identity.models import User
from backend.app.identity.session import ph, verify_password

router = APIRouter(include_in_schema=False)
security = HTTPBasic()


class GroupAdminInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=120, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=15, max_length=128)


def identity(credentials: Annotated[HTTPBasicCredentials, Depends(security)], session: Database):
    user = session.scalar(select(User).where(User.username == credentials.username))
    if not verify_password(user, credentials.password) or user.role not in {"platform_admin", "group_admin"}:
        raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Basic"})
    return user


LegacyUser = Annotated[User, Depends(identity)]


def platform(user):
    if user.role != "platform_admin" or user.group_id is not None:
        raise HTTPException(403, "Platform administration required")


def group_access(session, group_id, user):
    if user.role != "group_admin" or user.group_id != group_id:
        raise HTTPException(404, "Group not found")
    group = session.get(Group, group_id)
    if not group or not group.active:
        raise HTTPException(404, "Group not found")


def audit(session, request, user, group_id, action, entity_id, institution=None):
    set_tenant(session, group_id)
    session.flush()
    session.add(LegacyAudit(id=uid(), actor=user.id, group_id=group_id, action=action, entity_id=entity_id))
    record(
        session,
        request,
        group_id=group_id,
        actor_id=user.id,
        role="Platform Administrator" if user.role == "platform_admin" else "Group Administrator",
        action=action,
        entity_id=entity_id,
        institution_id=institution,
    )


@router.post("/groups", status_code=201)
def create_group(body: NameInput, request: Request, user: LegacyUser, session: Database):
    platform(user)
    row = Group(id=uid(), name=body.name)
    session.add(row)
    audit(session, request, user, row.id, "group.create", row.id)
    commit(session)
    return {"id": row.id, "name": row.name}


@router.post("/groups/{group_id}/admins", status_code=201)
def create_admin(group_id: str, body: GroupAdminInput, request: Request, user: LegacyUser, session: Database):
    platform(user)
    group = session.get(Group, group_id)
    if not group or not group.active:
        raise HTTPException(404, "Group not found")
    row = User(
        id=uid(),
        username=body.username,
        password_hash=ph.hash(body.password),
        group_id=group_id,
        role="group_admin",
    )
    session.add(row)
    audit(session, request, user, group_id, "admin.create", row.id)
    commit(session)
    return {"id": row.id, "username": row.username}


@router.get("/groups")
def groups(user: LegacyUser, session: Database):
    query = select(Group).order_by(Group.name).limit(100)
    if user.role != "platform_admin" or user.group_id is not None:
        query = query.where(Group.id == user.group_id, Group.active.is_(True))
    return [{"id": row.id, "name": row.name} for row in session.scalars(query)]


@router.post("/groups/{group_id}/institutions", status_code=201)
def create_institution(group_id: str, body: NameInput, request: Request, user: LegacyUser, session: Database):
    group_access(session, group_id, user)
    row = Institution(id=uid(), group_id=group_id, name=body.name)
    session.add(row)
    audit(session, request, user, group_id, "institution.create", row.id, row.id)
    commit(session)
    return {"id": row.id, "name": row.name}


@router.get("/groups/{group_id}/institutions")
def institutions(group_id: str, user: LegacyUser, session: Database):
    group_access(session, group_id, user)
    query = select(Institution).where(Institution.group_id == group_id).order_by(Institution.name).limit(100)
    return [{"id": row.id, "name": row.name} for row in session.scalars(query)]


def mount_legacy(app: FastAPI):
    def mount(path: str, kind: Kind):
        spec = CATALOG[kind]

        def parent(session, group_id, parent_id, user):
            group_access(session, group_id, user)
            row = lookup(session, spec.parent, group_id, parent_id)
            if any(not node.active for node in row):
                raise HTTPException(404, "Organization not found")
            return row

        def listing(group_id: str, parent_id: str, user: LegacyUser, session: Database, offset: int = 0):
            parent(session, group_id, parent_id, user)
            if offset < 0:
                raise HTTPException(422, "Invalid offset")
            model = spec.model
            rows = session.scalars(
                select(model)
                .where(getattr(model, spec.parent_column) == parent_id)
                .order_by(model.name, model.id)
                .offset(offset)
                .limit(100)
            )
            return [{"id": row.id, "name": row.name} for row in rows]

        def creating(
            group_id: str,
            parent_id: str,
            body: NameInput,
            request: Request,
            user: LegacyUser,
            session: Database,
        ):
            ancestors = parent(session, group_id, parent_id, user)
            row = spec.model(id=uid(), name=body.name, **{spec.parent_column: parent_id})
            session.add(row)
            audit(session, request, user, group_id, f"{kind}.create", row.id, institution_id(ancestors))
            commit(session)
            return {"id": row.id, "name": row.name}

        app.add_api_route(path, listing, methods=["GET"], include_in_schema=False)
        app.add_api_route(path, creating, methods=["POST"], status_code=201, include_in_schema=False)

    app.include_router(router)
    mount("/groups/{group_id}/institutions/{parent_id}/campuses", Kind.CAMPUS)
    mount("/groups/{group_id}/campuses/{parent_id}/departments", Kind.DEPARTMENT)
    mount("/groups/{group_id}/departments/{parent_id}/programs", Kind.PROGRAM)

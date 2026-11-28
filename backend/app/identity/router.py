from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select, update

from backend.app.core.database import Database, commit, set_tenant, uid, utcnow
from backend.app.directory.catalog import CATALOG, Kind, ancestry, lookup, path_query, require_active
from backend.app.directory.schemas import RegistryPage
from backend.app.directory.service import page
from backend.app.identity.models import Grant, LoginSession, Role, User
from backend.app.identity.permissions import LABELS, Permission
from backend.app.identity.policy import AuthenticatedUser, CurrentActor, available_access
from backend.app.identity.schemas import (
    AccessRegistry,
    AuthConfig,
    GrantView,
    RoleView,
    SessionView,
    UserView,
)
from backend.app.identity.session import (
    COOKIE,
    DUMMY_HASH,
    is_local,
    login_budget,
    ph,
    same_origin,
    start_local_session,
    token_hash,
    verify_password,
)

router = APIRouter(tags=["Identity and access"])
ACCESS = "/groups/{group_id}/access"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Strict):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class NewUser(Strict):
    username: str = Field(min_length=3, max_length=120, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str | None = Field(default=None, min_length=15, max_length=128)
    oidc_subject: str | None = Field(default=None, min_length=1, max_length=255)


class RoleInput(Strict):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")
    permissions: set[Permission] = Field(min_length=1)


class GrantInput(Strict):
    user_id: str = Field(min_length=36, max_length=36)
    role_id: str = Field(min_length=36, max_length=36)
    scope_kind: Kind
    scope_id: str = Field(min_length=36, max_length=36)
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_scope(self):
        if self.scope_kind not in {Kind.GROUP, Kind.INSTITUTION, Kind.CAMPUS, Kind.DEPARTMENT}:
            raise ValueError("Assign access at group, institution, campus or department level")
        if self.ends_at and self.ends_at <= (self.starts_at or utcnow()):
            raise ValueError("Access must end after it starts")
        return self


class UserStatus(Strict):
    active: bool


def account(body: NewUser, request: Request, group_id: str, role: str) -> User:
    if is_local(request):
        if not body.password or body.oidc_subject is not None:
            raise HTTPException(422, "Set a local password for this account")
    elif not body.oidc_subject or body.password is not None:
        raise HTTPException(422, "Provide the identity provider subject")
    return User(
        id=uid(),
        username=body.username,
        password_hash=ph.hash(body.password) if body.password else DUMMY_HASH,
        oidc_subject=body.oidc_subject,
        group_id=group_id,
        role=role,
    )


def show_user(user: User):
    return {
        "id": user.id,
        "username": user.username,
        "active": user.active,
        "owner": user.role == "group_admin",
    }


def show_role(role: Role):
    return {"id": role.id, "name": role.name, "permissions": role.permissions}


def utc(value: datetime | None):
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def show_grant(grant: Grant):
    return {
        "id": grant.id,
        "user_id": grant.user_id,
        "role_id": grant.role_id,
        "scope_kind": grant.scope_kind,
        "scope_id": grant.scope_id,
        "starts_at": utc(grant.starts_at),
        "ends_at": utc(grant.ends_at),
        "revoked_at": utc(grant.revoked_at),
    }


@router.get("/auth/config", response_model=AuthConfig)
def auth_config(request: Request):
    settings = request.app.state.settings
    return {
        "mode": settings.auth_mode,
        "issuer": settings.oidc_issuer,
        "client_id": settings.oidc_client_id,
        "required_acr": settings.oidc_required_acr,
    }


@router.post("/auth/session", status_code=204)
def login(body: Login, request: Request, response: Response, session: Database):
    if not is_local(request):
        raise HTTPException(404, "Local sign-in is disabled")
    same_origin(request)
    login_budget(session, request, body.username)
    user = session.scalar(select(User).where(User.username == body.username))
    if not verify_password(user, body.password):
        raise HTTPException(401, "Invalid username or password")
    start_local_session(session, request, response, user)


@router.delete("/auth/session", status_code=204)
def logout(request: Request, response: Response, session: Database):
    if not is_local(request):
        raise HTTPException(404, "Local sign-in is disabled")
    same_origin(request, required=True)
    token = request.cookies.get(COOKIE)
    if token:
        session.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(token)))
        session.commit()
    response.delete_cookie(COOKIE, path="/api/v1", httponly=True, samesite="strict")


@router.get("/auth/session", response_model=SessionView)
def session_info(user: AuthenticatedUser, session: Database):
    return {
        "username": user.username,
        "user_id": user.id,
        "group_id": user.group_id,
        "platform": user.group_id is None and user.role == "platform_admin",
        "access": [asdict(access) for access in available_access(session, user)],
    }


@router.post("/platform/groups/{group_id}/administrators", status_code=201, response_model=UserView)
def create_owner(body: NewUser, group_id: str, request: Request, actor: CurrentActor, session: Database):
    actor.need_platform()
    require_active(lookup(session, Kind.GROUP, group_id, group_id))
    set_tenant(session, group_id)
    user = account(body, request, group_id, "group_admin")
    session.add(user)
    actor.record(session, request, group_id, "access.administrator_created", user.id)
    commit(session)
    return show_user(user)


@router.get(ACCESS, response_model=AccessRegistry)
def list_access(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    q: Annotated[str, Query(max_length=120)] = "",
):
    actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    users = session.scalars(
        select(User)
        .where(User.group_id == group_id, User.username.icontains(q, autoescape=True))
        .order_by(User.username)
        .offset(offset)
        .limit(51)
    ).all()
    roles = session.scalars(select(Role).where(Role.group_id == group_id).order_by(Role.name)).all()
    grants = session.scalars(
        select(Grant)
        .where(Grant.group_id == group_id, Grant.user_id.in_([user.id for user in users[:50]]))
        .order_by(Grant.starts_at.desc())
    ).all()
    return {
        "users": [show_user(user) for user in users[:50]],
        "has_more_users": len(users) > 50,
        "roles": [show_role(role) for role in roles],
        "grants": [show_grant(grant) for grant in grants],
        "permissions": LABELS,
    }


@router.post(ACCESS + "/users", status_code=201, response_model=UserView)
def create_user(body: NewUser, group_id: str, request: Request, actor: CurrentActor, session: Database):
    actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    user = account(body, request, group_id, "member")
    session.add(user)
    actor.record(session, request, group_id, "access.user_created", user.id)
    commit(session)
    return show_user(user)


@router.patch(ACCESS + "/users/{user_id}", response_model=UserView)
def user_status(
    body: UserStatus,
    group_id: str,
    user_id: str,
    request: Request,
    actor: CurrentActor,
    session: Database,
):
    access = actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    if access.id != "owner":
        raise HTTPException(403, "Only a group administrator can change account status")
    user = session.scalar(
        select(User).where(User.group_id == group_id, User.id == user_id, User.role == "member")
    )
    if not user:
        raise HTTPException(404, "Group member not found")
    if user.active != body.active:
        user.active = body.active
        if not body.active:
            session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        actor.record(
            session, request, group_id, "access.user_status_changed", user.id, data={"active": body.active}
        )
        commit(session)
    return show_user(user)


@router.post(ACCESS + "/roles", status_code=201, response_model=RoleView)
def create_role(body: RoleInput, group_id: str, request: Request, actor: CurrentActor, session: Database):
    access = actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    if not body.permissions <= access.permissions:
        raise HTTPException(403, "You may only delegate permissions in your active role")
    role = Role(id=uid(), group_id=group_id, name=body.name.strip(), permissions=sorted(body.permissions))
    session.add(role)
    actor.record(
        session, request, group_id, "access.role_created", role.id, data={"permissions": role.permissions}
    )
    commit(session)
    return show_role(role)


@router.post(ACCESS + "/grants", status_code=201, response_model=GrantView)
def create_grant(body: GrantInput, group_id: str, request: Request, actor: CurrentActor, session: Database):
    access = actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    require_active(lookup(session, body.scope_kind, group_id, body.scope_id))
    user = session.scalar(select(User).where(User.id == body.user_id, User.group_id == group_id))
    role = session.scalar(select(Role).where(Role.id == body.role_id, Role.group_id == group_id))
    if not user or user.role != "member" or not role:
        raise HTTPException(404, "Group member or role not found")
    if user.id == actor.user.id or not set(role.permissions) <= access.permissions:
        raise HTTPException(403, "You may not grant this role")
    starts_at = body.starts_at or utcnow()
    if body.ends_at and body.ends_at <= starts_at:
        raise HTTPException(422, "Access must end after it starts")
    grant = Grant(
        id=uid(),
        group_id=group_id,
        role_id=role.id,
        user_id=user.id,
        scope_kind=body.scope_kind,
        scope_id=body.scope_id,
        starts_at=starts_at,
        ends_at=body.ends_at,
    )
    session.add(grant)
    actor.record(
        session,
        request,
        group_id,
        "access.role_granted",
        grant.id,
        data={
            "role_id": role.id,
            "user_id": user.id,
            "scope_kind": body.scope_kind,
            "scope_id": body.scope_id,
        },
    )
    commit(session)
    return show_grant(grant)


@router.delete(ACCESS + "/grants/{grant_id}", status_code=204)
def revoke_grant(group_id: str, grant_id: str, request: Request, actor: CurrentActor, session: Database):
    access = actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    result = session.execute(
        select(Grant, Role)
        .join(Role, (Role.id == Grant.role_id) & (Role.group_id == Grant.group_id))
        .where(Grant.group_id == group_id, Grant.id == grant_id)
    ).first()
    if not result:
        raise HTTPException(404, "Role assignment not found")
    grant, role = result
    if not set(role.permissions) <= access.permissions:
        raise HTTPException(403, "You may not revoke this role")
    revoked = session.scalar(
        update(Grant)
        .where(Grant.group_id == group_id, Grant.id == grant.id, Grant.revoked_at.is_(None))
        .values(revoked_at=utcnow())
        .returning(Grant.id)
    )
    if revoked:
        actor.record(session, request, group_id, "access.role_revoked", grant.id)
        commit(session)


@router.get(ACCESS + "/scopes/{kind}", response_model=RegistryPage)
def scope_choices(
    group_id: str,
    kind: Kind,
    actor: CurrentActor,
    session: Database,
    q: Annotated[str, Query(max_length=120)] = "",
):
    actor.require(group_id, Permission.ACCESS_MANAGE, group_only=True)
    if kind not in {Kind.INSTITUTION, Kind.CAMPUS, Kind.DEPARTMENT}:
        raise HTTPException(404, "Scope type not found")
    model = CATALOG[kind].model
    query = path_query(kind, group_id).where(
        model.name.icontains(q, autoescape=True),
        *(CATALOG[node].model.active.is_(True) for node in ancestry(kind)),
    )
    return page(session, query, model, 0, 100, False)

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from backend.app.directory.catalog import Kind
from backend.app.identity.permissions import Permission


class AuthConfig(BaseModel):
    mode: Literal["local", "oidc"]
    issuer: str | None
    client_id: str | None
    required_acr: str | None


class AccessView(BaseModel):
    id: str
    role: str
    role_id: str | None
    scope_kind: Kind
    scope_id: str
    scope_name: str
    permissions: set[Permission]


class SessionView(BaseModel):
    username: str
    user_id: str
    group_id: str | None
    platform: bool
    access: list[AccessView]


class UserView(BaseModel):
    id: str
    username: str
    active: bool
    owner: bool


class RoleView(BaseModel):
    id: str
    name: str
    permissions: list[Permission]


class GrantView(BaseModel):
    id: str
    user_id: str
    role_id: str
    scope_kind: Kind
    scope_id: str
    starts_at: datetime
    ends_at: datetime | None
    revoked_at: datetime | None


class AccessRegistry(BaseModel):
    users: list[UserView]
    has_more_users: bool
    roles: list[RoleView]
    grants: list[GrantView]
    permissions: dict[Permission, str]

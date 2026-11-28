from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.app.audit import service as audit
from backend.app.core.database import Database, set_tenant, utcnow
from backend.app.directory.catalog import Kind, ancestry, lookup
from backend.app.directory.models import Group, Institution
from backend.app.identity.models import Grant, Role, User
from backend.app.identity.permissions import Permission
from backend.app.identity.session import AuthenticatedUser


@dataclass(frozen=True)
class Access:
    id: str
    role: str
    permissions: frozenset[Permission]
    scope_kind: Kind
    scope_id: str
    scope_name: str
    role_id: str | None = None


@dataclass(frozen=True)
class Actor:
    user: User
    access: Access | None

    @property
    def platform(self) -> bool:
        return self.user.group_id is None and self.user.role == "platform_admin"

    def tenant(self, group_id: str) -> Access:
        if not self.access or self.user.group_id != group_id:
            raise HTTPException(404, "Organization not found")
        return self.access

    def need_platform(self) -> None:
        if not self.platform:
            raise HTTPException(403, "Platform administration is required")

    def require(self, group_id: str, permission: Permission, *, group_only: bool = False) -> Access:
        access = self.tenant(group_id)
        if permission not in access.permissions or (group_only and access.scope_kind != Kind.GROUP):
            raise HTTPException(403, "Your active role does not have this permission")
        return access

    def record(
        self, session: Session, request: Request, group_id: str, action: str, entity_id: str, **details
    ):
        audit.record(
            session,
            request,
            group_id=group_id,
            actor_id=self.user.id,
            role=self.access.role if self.access else "Platform Administrator",
            action=action,
            entity_id=entity_id,
            **details,
        )


def available_access(session: Session, user: User) -> list[Access]:
    if not user.group_id:
        return []
    group = session.get(Group, user.group_id)
    if not group or not group.active:
        return []
    set_tenant(session, group.id)
    if user.role == "group_admin":
        return [
            Access("owner", "Group Administrator", frozenset(Permission), Kind.GROUP, group.id, group.name)
        ]
    now = utcnow()
    assignments = session.execute(
        select(Grant, Role)
        .join(Role, (Role.id == Grant.role_id) & (Role.group_id == Grant.group_id))
        .where(
            Grant.group_id == group.id,
            Grant.user_id == user.id,
            Grant.revoked_at.is_(None),
            Grant.starts_at <= now,
            or_(Grant.ends_at.is_(None), Grant.ends_at > now),
        )
        .order_by(Role.name, Grant.id)
    )
    available = []
    for grant, role in assignments:
        kind = Kind(grant.scope_kind)
        try:
            path = lookup(session, kind, group.id, grant.scope_id)
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        if all(node.active for node in path):
            available.append(
                Access(
                    grant.id,
                    role.name,
                    frozenset(map(Permission, role.permissions)),
                    kind,
                    grant.scope_id,
                    path[0].name,
                    role.id,
                )
            )
    return available


def current_actor(
    user: AuthenticatedUser,
    session: Database,
    grant: Annotated[str | None, Header(alias="X-ICMS-Grant", max_length=36)] = None,
) -> Actor:
    access = available_access(session, user)
    if grant:
        selected = next((item for item in access if item.id == grant), None)
        if selected is None:
            raise HTTPException(403, "The selected role is unavailable")
    else:
        selected = access[0] if access else None
    return Actor(user, selected)


CurrentActor = Annotated[Actor, Depends(current_actor)]


def institution_scope(
    session: Session,
    actor: Actor,
    group_id: str,
    permission: Permission,
    institution_id: str | None = None,
):
    access = actor.require(group_id, permission)
    if access.scope_kind not in ancestry(Kind.INSTITUTION):
        raise HTTPException(403, "An institution or group role is required")
    if access.scope_kind == Kind.INSTITUTION:
        if institution_id and institution_id != access.scope_id:
            raise HTTPException(404, "Institution not found")
        institution_id = access.scope_id
    if institution_id:
        institution = session.scalar(
            select(Institution).where(Institution.group_id == group_id, Institution.id == institution_id)
        )
        if not institution or not institution.active:
            raise HTTPException(404, "Institution not found")
    return institution_id

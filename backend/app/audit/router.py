from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from backend.app.audit.models import AuditEntry
from backend.app.audit.service import verify
from backend.app.core.database import Database, iso_utc
from backend.app.identity.permissions import Permission
from backend.app.identity.policy import CurrentActor

router = APIRouter(prefix="/groups/{group_id}/audit", tags=["Audit"])


def audit_item(entry: AuditEntry):
    return {
        "sequence": entry.sequence,
        "occurred_at": iso_utc(entry.occurred_at),
        "role": entry.role,
        "action": entry.action,
        "entity_id": entry.entity_id,
        "institution_id": entry.institution_id,
        "actor_id": entry.actor_id,
        "request_id": entry.request_id,
        "data": entry.data,
        "digest": entry.digest,
    }


@router.get("")
def list_audit(
    group_id: str,
    actor: CurrentActor,
    session: Database,
    before: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    actor.require(group_id, Permission.AUDIT_READ, group_only=True)
    query = select(AuditEntry).where(AuditEntry.group_id == group_id)
    if before is not None:
        query = query.where(AuditEntry.sequence < before)
    entries = session.scalars(query.order_by(AuditEntry.sequence.desc()).limit(limit + 1)).all()
    return {
        "items": [audit_item(entry) for entry in entries[:limit]],
        "next_before": entries[limit - 1].sequence if len(entries) > limit else None,
    }


@router.post("/verify")
def verify_audit(group_id: str, actor: CurrentActor, session: Database):
    actor.require(group_id, Permission.AUDIT_READ, group_only=True)
    valid, checked = verify(session, group_id)
    return {"valid": valid, "checked": checked}

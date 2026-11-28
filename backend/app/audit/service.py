import hashlib
import hmac
import json

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.audit.models import AuditEntry, AuditHead
from backend.app.core.database import insert_on_conflict, iso_utc, utcnow

GENESIS = "0" * 64


def hash_entry(entry: AuditEntry) -> str:
    message = {
        "format": 1,
        "group_id": entry.group_id,
        "institution_id": entry.institution_id,
        "sequence": entry.sequence,
        "actor_id": entry.actor_id,
        "role": entry.role,
        "action": entry.action,
        "entity_id": entry.entity_id,
        "request_id": entry.request_id,
        "occurred_at": iso_utc(entry.occurred_at),
        "data": entry.data,
        "previous_digest": entry.previous_digest,
    }
    canonical = json.dumps(message, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def record(
    session: Session,
    request: Request,
    *,
    group_id: str,
    actor_id: str,
    role: str,
    action: str,
    entity_id: str,
    institution_id: str | None = None,
    data: dict | None = None,
) -> None:
    session.flush()
    session.execute(
        insert_on_conflict(session, AuditHead)
        .values(group_id=group_id, sequence=0, digest=GENESIS)
        .on_conflict_do_nothing(index_elements=[AuditHead.group_id])
    )
    # Updating the head obtains the stream's write lock before reading its predecessor.
    sequence, previous = session.execute(
        update(AuditHead)
        .where(AuditHead.group_id == group_id)
        .values(sequence=AuditHead.sequence + 1)
        .returning(AuditHead.sequence, AuditHead.digest)
    ).one()
    entry = AuditEntry(
        group_id=group_id,
        sequence=sequence,
        institution_id=institution_id,
        actor_id=actor_id,
        role=role,
        action=action,
        entity_id=entity_id,
        request_id=request.state.request_id,
        occurred_at=utcnow(),
        data=data or {},
        previous_digest=previous,
    )
    entry.digest = hash_entry(entry)
    session.add(entry)
    session.execute(update(AuditHead).where(AuditHead.group_id == group_id).values(digest=entry.digest))


def verify(session: Session, group_id: str) -> tuple[bool, int]:
    # PostgreSQL locks the head through verification. SQLite reads one transaction snapshot.
    if session.get_bind().dialect.name == "sqlite":
        session.connection().exec_driver_sql("BEGIN")
    head = session.scalar(select(AuditHead).where(AuditHead.group_id == group_id).with_for_update())
    previous = GENESIS
    count = 0
    entries = session.scalars(
        select(AuditEntry)
        .where(AuditEntry.group_id == group_id)
        .order_by(AuditEntry.sequence)
        .execution_options(yield_per=100)
    )
    for entry in entries:
        if (
            entry.sequence != count + 1
            or not hmac.compare_digest(entry.previous_digest, previous)
            or not hmac.compare_digest(entry.digest, hash_entry(entry))
        ):
            return False, count
        previous = entry.digest
        count += 1
    return (count == 0 if head is None else count == head.sequence and previous == head.digest), count

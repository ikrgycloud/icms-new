from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from sqlalchemy import create_engine, event, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


def uid() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)  # SQLite returns naive UTC datetimes.
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def make_engine(database_url: str):
    engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def sqlite_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine


def db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as session:
        yield session


Database = Annotated[Session, Depends(db)]


def set_tenant(session: Session, group_id: str) -> None:
    """Bind PostgreSQL RLS to this transaction after application authorization."""
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT set_config('icms.group_id', :group_id, true)"), {"group_id": group_id})


def commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "The record conflicts with existing data") from None


def insert_on_conflict(session: Session, model):
    if session.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert(model)


def lock_versioned(session: Session, row) -> None:
    """Acquire a write lock in SQLite and PostgreSQL without changing the record version."""
    model = type(row)
    session.execute(
        update(model)
        .where(model.id == row.id)
        .values(version=model.version)
        .execution_options(synchronize_session=False)
    )
    session.refresh(row)

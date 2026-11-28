"""Greenfield organization registry; development only."""
import os
from uuid import uuid4
from typing import Annotated
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import create_engine, String, ForeignKey, UniqueConstraint, select, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy.exc import IntegrityError
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

class Base(DeclarativeBase): pass
class Group(Base):
    __tablename__ = 'education_groups'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
class Institution(Base):
    __tablename__ = 'institutions'
    __table_args__ = (UniqueConstraint('group_id','name'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey('education_groups.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))
class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(500))
    group_id: Mapped[str | None] = mapped_column(ForeignKey('education_groups.id'), index=True)
    role: Mapped[str] = mapped_column(String(30))
class Audit(Base):
    __tablename__ = 'audit_events'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor: Mapped[str] = mapped_column(ForeignKey('users.id'))
    group_id: Mapped[str] = mapped_column(ForeignKey('education_groups.id'), index=True)
    action: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[str] = mapped_column(String(36))
class NameInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    name: str = Field(min_length=1,max_length=200)
class GroupAdminInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3,max_length=120,pattern=r'^[a-zA-Z0-9_.-]+$')
    password: str = Field(min_length=15,max_length=128)
ph = PasswordHasher()
security = HTTPBasic()
def uid(): return str(uuid4())
def make_app(database_url: str):
    engine = create_engine(database_url, pool_pre_ping=True)
    if database_url.startswith('sqlite'):
        @event.listens_for(engine,'connect')
        def sqlite_fk(conn, _): conn.execute('PRAGMA foreign_keys=ON')
    app = FastAPI(title='ICMS Enterprise — organization foundation')
    app.state.engine = engine
    def db():
        with Session(engine) as s: yield s
    def actor(credentials: Annotated[HTTPBasicCredentials, Depends(security)], s: Session = Depends(db)):
        user = s.scalar(select(User).where(User.username == credentials.username))
        try:
            valid = ph.verify(user.password_hash, credentials.password) if user else False
        except VerificationError: valid = False
        if not valid: raise HTTPException(401,'Invalid credentials',headers={'WWW-Authenticate':'Basic'})
        return user
    def platform(user: User = Depends(actor)):
        if user.role != 'platform_admin' or user.group_id is not None: raise HTTPException(403,'Platform administration required')
        return user
    def group_access(group_id: str, user: User):
        if user.role != 'group_admin' or user.group_id != group_id: raise HTTPException(404,'Group not found')
    def audit(s, user, group_id, action, entity):
        s.add(Audit(id=uid(),actor=user.id,group_id=group_id,action=action,entity_id=entity))
    def commit(s):
        try: s.commit()
        except IntegrityError:
            s.rollback(); raise HTTPException(409,'Conflicting record')
    @app.get('/health')
    def health(s: Session = Depends(db)):
        from sqlalchemy import text
        s.execute(text('SELECT 1')); return {'status':'ok'}
    @app.post('/groups',status_code=201)
    def create_group(body: NameInput, user: User = Depends(platform), s: Session = Depends(db)):
        g = Group(id=uid(),name=body.name); s.add(g)
        try: s.flush()
        except IntegrityError: s.rollback(); raise HTTPException(409,'Group exists')
        audit(s,user,g.id,'group.create',g.id); commit(s); return {'id':g.id,'name':g.name}
    @app.post('/groups/{group_id}/admins',status_code=201)
    def create_admin(group_id: str, body: GroupAdminInput, user: User = Depends(platform), s: Session = Depends(db)):
        if not s.get(Group,group_id): raise HTTPException(404,'Group not found')
        u=User(id=uid(),username=body.username,password_hash=ph.hash(body.password),group_id=group_id,role='group_admin')
        s.add(u); audit(s,user,group_id,'admin.create',u.id); commit(s); return {'id':u.id,'username':u.username}
    @app.get('/groups')
    def groups(user: User = Depends(actor), s: Session = Depends(db)):
        q=select(Group).order_by(Group.name).limit(100)
        if user.role != 'platform_admin' or user.group_id is not None: q=q.where(Group.id==user.group_id)
        return [{'id':g.id,'name':g.name} for g in s.scalars(q)]
    @app.post('/groups/{group_id}/institutions',status_code=201)
    def create_institution(group_id: str, body: NameInput, user: User = Depends(actor), s: Session = Depends(db)):
        group_access(group_id,user)
        i=Institution(id=uid(),group_id=group_id,name=body.name); s.add(i); audit(s,user,group_id,'institution.create',i.id); commit(s); return {'id':i.id,'name':i.name}
    @app.get('/groups/{group_id}/institutions')
    def institutions(group_id: str, user: User = Depends(actor), s: Session = Depends(db)):
        group_access(group_id,user)
        return [{'id':i.id,'name':i.name} for i in s.scalars(select(Institution).where(Institution.group_id==group_id).order_by(Institution.name).limit(100))]
    from organization import register
    register(app, db, actor, group_access, audit, commit)
    return app

app=make_app(os.getenv('DATABASE_URL','sqlite:///icms.db'))

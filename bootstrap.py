"""One-time local development bootstrap; no default credentials."""
from getpass import getpass
from sqlalchemy import select
from sqlalchemy.orm import Session
from app import app, Base, User, ph, uid
engine=app.state.engine
Base.metadata.create_all(engine)
with Session(engine) as s:
    if s.scalar(select(User).where(User.role=='platform_admin')): raise SystemExit('Platform administrator already exists')
    password=getpass('Platform admin password (15+ characters): ')
    if not 15 <= len(password) <= 128: raise SystemExit('Invalid password length')
    s.add(User(id=uid(),username='platform-admin',password_hash=ph.hash(password),group_id=None,role='platform_admin'))
    s.commit()

import os
import secrets
from dataclasses import dataclass
from uuid import uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from backend.app.cli import alembic_config
from backend.app.core.database import uid
from backend.app.identity.models import User
from backend.app.identity.session import ph
from backend.app.main import make_app

ADMIN_PASSWORD = secrets.token_urlsafe(24)
ORIGIN = {"Origin": "http://testserver"}
API = "/api/v1"


@pytest.fixture(params=["sqlite", "postgresql"] if os.getenv("ICMS_TEST_POSTGRES_URL") else ["sqlite"])
def migrated_database(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        url = f"sqlite:///{tmp_path / 'icms.db'}"
        monkeypatch.setenv("DATABASE_URL", url)
        command.upgrade(alembic_config(), "head")
        yield url
    else:
        admin_url = make_url(os.environ["ICMS_TEST_POSTGRES_URL"])
        schema = f"icms_test_{uuid4().hex}"
        engine = create_engine(admin_url)
        with engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
        url = admin_url.update_query_dict({"options": f"-c search_path={schema}"}).render_as_string(
            hide_password=False
        )
        monkeypatch.setenv("DATABASE_URL", url)
        try:
            command.upgrade(alembic_config(), "head")
            yield url
        finally:
            # Only the disposable schema created by this fixture is removed.
            with engine.begin() as connection:
                connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
            engine.dispose()


def sign_in(client: TestClient, username: str):
    response = client.post(f"{API}/auth/session", json={"username": username, "password": ADMIN_PASSWORD})
    assert response.status_code == 204, response.text


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json() if response.content else None


@dataclass
class ICMS:
    app: object

    def client(self, username: str | None = None):
        client = TestClient(self.app, headers=ORIGIN)
        if username:
            sign_in(client, username)
        return client

    def group(self, name: str, owner: str):
        with self.client("platform-admin") as platform:
            group = checked(platform.post(f"{API}/platform/groups", json={"name": name}), 201)
            checked(
                platform.post(
                    f"{API}/platform/groups/{group['id']}/administrators",
                    json={
                        "username": owner,
                        "password": ADMIN_PASSWORD,
                    },
                ),
                201,
            )
        return f"{API}/groups/{group['id']}", group["id"]

    def member(self, client, base, username, permissions, scope_kind, scope_id, **timing):
        user = checked(
            client.post(
                f"{base}/access/users",
                json={
                    "username": username,
                    "password": ADMIN_PASSWORD,
                },
            ),
            201,
        )
        role = checked(
            client.post(
                f"{base}/access/roles",
                json={
                    "name": f"{username} role",
                    "permissions": permissions,
                },
            ),
            201,
        )
        grant = checked(
            client.post(
                f"{base}/access/grants",
                json={
                    "user_id": user["id"],
                    "role_id": role["id"],
                    "scope_kind": scope_kind,
                    "scope_id": scope_id,
                    **timing,
                },
            ),
            201,
        )
        return user, role, grant


@pytest.fixture
def icms(migrated_database):
    app = make_app(migrated_database)
    with Session(app.state.engine) as session:
        session.add(
            User(
                id=uid(),
                username="platform-admin",
                password_hash=ph.hash(ADMIN_PASSWORD),
                role="platform_admin",
            )
        )
        session.commit()
    yield ICMS(app)
    app.state.engine.dispose()

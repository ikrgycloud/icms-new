from datetime import UTC, datetime
from types import SimpleNamespace

import jwt
from alembic import command
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.cli import adopt_legacy, alembic_config
from backend.app.core.config import Settings
from backend.app.core.database import make_engine, uid
from backend.app.directory.models import Group, Institution, Program
from backend.app.identity.models import User
from backend.app.identity.session import DUMMY_HASH
from backend.app.main import make_app
from backend.tests.conftest import API, checked


def test_adopt_original_database_and_preserve_rows(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'legacy.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(alembic_config(), "0001")
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE alembic_version"))  # Simulate a pre-Alembic database.
        for table, fields in [
            ("education_groups", "'group', 'Legacy Group'"),
            ("institutions", "'college', 'group', 'Legacy College'"),
            ("campuses", "'campus', 'college', 'Campus'"),
            ("departments", "'dept', 'campus', 'Department'"),
            ("programs", "'prog', 'dept', 'Legacy Program'"),
        ]:
            connection.exec_driver_sql(f"INSERT INTO {table} VALUES ({fields})")
    adopt_legacy(engine)
    command.upgrade(alembic_config(), "head")
    with Session(engine) as db:
        assert db.scalar(select(Group).where(Group.active.is_(True))).name == "Legacy Group"
        assert db.scalar(select(Institution)).version == 1
        assert db.scalar(select(Program)).id == "prog"
        assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    command.check(alembic_config())
    engine.dispose()


def test_oidc_checks_audience_issuer_mfa_and_local_identity(migrated_database):
    settings = Settings(
        database_url=migrated_database,
        auth_mode="oidc",
        oidc_issuer="https://issuer.example/realms/test",
        oidc_jwks_url="https://issuer.example/jwks",
        oidc_audience="icms-api",
        oidc_client_id="icms-web",
        oidc_required_acr="mfa",
    )
    app = make_app(settings=settings, legacy=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    app.state.jwks = SimpleNamespace(key_for=lambda _: key.public_key())
    with Session(app.state.engine) as db:
        db.add(
            User(
                id=uid(),
                username="federated-admin",
                password_hash=DUMMY_HASH,
                role="platform_admin",
                oidc_subject="trusted-provider-subject",
            )
        )
        db.commit()
    now = int(datetime.now(UTC).timestamp())
    valid = {
        "iss": settings.oidc_issuer,
        "aud": settings.oidc_audience,
        "sub": "trusted-provider-subject",
        "iat": now,
        "exp": now + 120,
        "typ": "Bearer",
        "azp": "icms-web",
        "acr": "mfa",
    }
    with TestClient(app) as client:

        def authenticate(updates=None, signing_key=key):
            token = jwt.encode(
                valid | (updates or {}), signing_key, algorithm="RS256", headers={"kid": "test"}
            )
            return client.get(f"{API}/auth/session", headers={"Authorization": f"Bearer {token}"})

        assert checked(authenticate())["username"] == "federated-admin"
        for updates in (
            {"acr": "single-factor"},
            {"sub": "unknown"},
            {"aud": "other-app"},
            {"iss": "https://other.example"},
            {"exp": now - 1},
            {"exp": now + 1800},
            {"typ": "ID"},
            {"azp": "another-client"},
        ):
            checked(authenticate(updates), 401)
        another_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        checked(authenticate(signing_key=another_key), 401)
        checked(
            client.post(f"{API}/auth/session", json={"username": "federated-admin", "password": "unused"}),
            404,
        )
        checked(client.get("/groups"), 404)


def test_signing_key_refresh_is_throttled_and_expired_keys_are_replaced(monkeypatch):
    from backend.app.identity import jwks

    current = 100.0
    calls = []
    keys = jwks.SigningKeys("https://id.example.com/keys")

    def provider():
        calls.append(current)
        return [SimpleNamespace(key_id=f"key-{len(calls)}", key=len(calls))]

    monkeypatch.setattr(jwks, "monotonic", lambda: current)
    monkeypatch.setattr(keys._source, "get_signing_keys", provider)
    assert keys.key_for("key-1") == 1
    assert keys.key_for("unrecognized") is None
    assert calls == [100]
    current = 116
    assert keys.key_for("key-2") == 2
    assert keys.key_for("key-1") is None
    current = 420
    assert keys.key_for("key-2") is None
    assert calls == [100, 116, 420]

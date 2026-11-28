import subprocess
import sys
from dataclasses import replace

import pytest
from alembic import command
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, load_database_url
from backend.app.core.deployment import alembic_config
from backend.app.main import make_app


def test_release_configuration_requires_verified_database_and_browser_issuer():
    config = Settings(
        environment="production",
        auth_mode="oidc",
        public_origin="https://app.example.com",
        oidc_issuer="https://id.example.com/realms/icms",
        oidc_jwks_url="https://id.example.com/keys",
        oidc_required_acr="mfa",
        oidc_client_id="icms",
        oidc_audience="api",
        database_url="postgresql+psycopg://runtime@postgres.example.com/icms?sslmode=verify-full",
    )
    assert config.deployed
    for changes in (
        {"auth_mode": "local"},
        {"public_origin": "http://app.example.com"},
        {"oidc_client_id": None},
        {"database_url": "postgresql+psycopg://runtime@postgres.example.com/icms?sslmode=require"},
        {"database_url": config.database_url + "&hostaddr=127.0.0.1"},
    ):
        with pytest.raises(ValueError):
            replace(config, **changes)


def test_database_connection_file_and_revision_readiness(tmp_path, monkeypatch):
    path = tmp_path / "database-url"
    url = f"sqlite:///{tmp_path / 'release.db'}"
    path.write_text(url + "\n")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL_FILE", str(path))
    assert load_database_url() == url
    with TestClient(make_app(url)) as client:
        assert client.get("/livez").status_code == 200
        assert client.get("/readyz").status_code == 503
        command.upgrade(alembic_config(), "head")
        response = client.get("/readyz")
        assert response.json() == {"status": "ok"}
        assert response.headers["cache-control"] == "no-store"
    monkeypatch.setenv("DATABASE_URL", url)
    with pytest.raises(ValueError, match="either DATABASE_URL"):
        load_database_url()


def test_static_routes_keep_api_errors_and_cache_fingerprinted_assets(tmp_path):
    (tmp_path / "index.html").write_text("<title>ICMS workspace</title>")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "workspace-1a2b3c.js").write_text("console.log('workspace')")
    with TestClient(make_app(settings=Settings(web_root=tmp_path))) as client:
        page = client.get("/auth/callback?code=fixture")
        assert "ICMS workspace" in page.text
        assert page.headers["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        asset = client.get("/assets/workspace-1a2b3c.js")
        assert asset.headers["cache-control"].endswith("immutable")
        assert client.get("/assets/missing.js").status_code == 404
        assert client.get("/api/v1/unknown").status_code == 404


def test_bootstrap_as_standalone_command_uses_database_schema(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'bootstrap.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    command.upgrade(alembic_config(), "head")
    subprocess.run(
        [sys.executable, "-m", "backend.app.cli", "bootstrap", "--password-stdin"],
        input="local-fixture-passphrase\n",
        capture_output=True,
        text=True,
        check=True,
    )

import logging
from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi import FastAPI, HTTPException
from jwt import PyJWKClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.admissions.router import router as admissions_router
from backend.app.audit.router import router as audit_router
from backend.app.core.config import Settings
from backend.app.core.database import Database, make_engine
from backend.app.core.http import install_http
from backend.app.directory.router import router as directory_router
from backend.app.governance.router import router as governance_router
from backend.app.identity.router import router as identity_router

logger = logging.getLogger("icms")


def make_app(
    database_url: str | None = None, *, settings: Settings | None = None, legacy: bool = False
) -> FastAPI:
    settings = settings or Settings.load()
    if database_url is not None:
        settings = replace(settings, database_url=database_url)
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_):
        yield
        engine.dispose()

    app = FastAPI(title="ICMS Enterprise", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    if settings.auth_mode == "oidc":
        app.state.jwks = PyJWKClient(settings.oidc_jwks_url, timeout=5, lifespan=300)
    install_http(app)

    @app.get("/health", tags=["Health"])
    def health(session: Database):
        try:
            session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            raise HTTPException(503, "Database is unavailable") from None
        return {"status": "ok"}

    for router in (identity_router, directory_router, audit_router, governance_router, admissions_router):
        app.include_router(router, prefix="/api/v1")
    if legacy and settings.auth_mode == "local":
        from backend.app.legacy import mount_legacy

        mount_legacy(app)
    return app


app = make_app()

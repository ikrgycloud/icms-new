from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from backend.app.academics.calendars import router as calendars_router
from backend.app.admissions.router import router as admissions_router
from backend.app.alumni.router import router as alumni_router
from backend.app.assessments.course_router import router as course_results_router
from backend.app.assessments.router import router as assessments_router
from backend.app.audit.router import router as audit_router
from backend.app.core.config import Settings
from backend.app.core.database import Database, make_engine
from backend.app.core.deployment import DeploymentError, check_database
from backend.app.core.http import install_http
from backend.app.core.web import WorkspaceFiles
from backend.app.directory.router import router as directory_router
from backend.app.faculty.planning_router import router as faculty_planning_router
from backend.app.faculty.router import router as faculty_router
from backend.app.governance.router import router as governance_router
from backend.app.graduation.router import router as graduation_router
from backend.app.identity.jwks import SigningKeys
from backend.app.identity.router import router as identity_router
from backend.app.placements.router import router as placements_router
from backend.app.progression.router import router as progression_router
from backend.app.standing.router import router as standing_router
from backend.app.students.card_router import router as student_card_router
from backend.app.students.history import router as student_history_router
from backend.app.students.router import router as students_router
from backend.app.teaching.router import router as teaching_router
from backend.app.timetable.router import router as timetable_router


def make_app(
    database_url: str | None = None, *, settings: Settings | None = None, legacy: bool = False
) -> FastAPI:
    settings = settings or Settings.load()
    if database_url is not None:
        settings = replace(settings, database_url=database_url)
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_):
        try:
            if settings.deployed:
                await run_in_threadpool(check_database, engine, deployed=True)
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="ICMS Enterprise",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.deployed else "/docs",
        redoc_url=None if settings.deployed else "/redoc",
        openapi_url=None if settings.deployed else "/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = engine
    if settings.auth_mode == "oidc":
        app.state.jwks = SigningKeys(settings.oidc_jwks_url)
    install_http(app)

    @app.get("/health", tags=["Health"])
    def health(session: Database):
        try:
            session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            raise HTTPException(503, "Database is unavailable") from None
        return {"status": "ok"}

    @app.get("/livez", include_in_schema=False)
    def live():
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def ready():
        try:
            check_database(engine, deployed=settings.deployed)
        except DeploymentError:
            raise HTTPException(503, "Application is not ready") from None
        return {"status": "ok"}

    for router in (
        identity_router,
        directory_router,
        audit_router,
        governance_router,
        admissions_router,
        calendars_router,
        faculty_router,
        faculty_planning_router,
        teaching_router,
        timetable_router,
        assessments_router,
        course_results_router,
        progression_router,
        standing_router,
        students_router,
        student_history_router,
        student_card_router,
        placements_router,
        graduation_router,
        alumni_router,
    ):
        app.include_router(router, prefix="/api/v1")
    if legacy and settings.auth_mode == "local":
        from backend.app.legacy import mount_legacy

        mount_legacy(app)
    if settings.web_root:
        app.mount("/", WorkspaceFiles(settings.web_root, settings), name="workspace")
    return app


app = make_app()

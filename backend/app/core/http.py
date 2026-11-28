import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from backend.app.core.database import uid

logger = logging.getLogger("icms.http")


def install_http(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = uid()
        started = time.monotonic()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        except Exception as exc:
            logger.error(
                "request failed request_id=%s error=%s", request.state.request_id, type(exc).__name__
            )
            response = error(request, 500, "An unexpected error occurred")
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", "unmatched")
            logger.info(
                "request_id=%s method=%s route=%s status=%s duration_ms=%d",
                request.state.request_id,
                request.method,
                route,
                status,
                (time.monotonic() - started) * 1000,
            )
            if "response" in locals():
                response.headers["X-Request-ID"] = request.state.request_id
                response.headers["X-Content-Type-Options"] = "nosniff"
                response.headers["Referrer-Policy"] = (
                    "no-referrer" if request.url.path == "/auth/callback" else "same-origin"
                )
                response.headers["X-Frame-Options"] = "DENY"
                if app.state.settings.deployed:
                    response.headers["Strict-Transport-Security"] = "max-age=31536000"
                if request.url.path.startswith("/api/") or request.url.path in {
                    "/readyz",
                    "/livez",
                    "/health",
                    "/auth/callback",
                }:
                    response.headers["Cache-Control"] = "no-store"

    @app.exception_handler(HTTPException)
    async def request_error(request: Request, exc: HTTPException):
        if request.url.path.startswith("/api/v1/"):
            return error(request, exc.status_code, exc.detail, exc.headers)
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(IntegrityError)
    async def database_conflict(request: Request, _):
        return error(request, 409, "The record conflicts with existing data")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(map(str, item["loc"])), "code": item["type"]} for item in exc.errors()]
        return error(request, 422, "Check the submitted fields", fields=fields)


def error(request: Request, status: int, message: str, headers=None, *, fields=None):
    detail = {"message": message, "request_id": request.state.request_id}
    if fields is not None:
        detail["fields"] = fields
    return JSONResponse({"error": detail}, status_code=status, headers=headers)

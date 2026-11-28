from pathlib import Path
from urllib.parse import urlsplit

from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

from backend.app.core.config import Settings

RESERVED = {"api", "docs", "redoc", "openapi.json", "health", "livez", "readyz", "assets"}


class WorkspaceFiles(StaticFiles):
    """Serve the browser workspace and fall back to its client router for page navigations."""

    def __init__(self, root: Path, settings: Settings):
        if not (root / "index.html").is_file():
            raise RuntimeError("The built ICMS workspace is missing index.html")
        super().__init__(directory=root, html=True)
        provider = urlsplit(settings.oidc_issuer or "")
        issuer_origin = f"{provider.scheme}://{provider.netloc}" if provider.netloc else ""
        sources = f"'self' {issuer_origin}".rstrip()
        self.csp = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            f"connect-src {sources}; form-action {sources}; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )

    async def get_response(self, path, scope):
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            first, _, last = path.partition("/")
            leaf = last.rsplit("/", 1)[-1] if last else first
            if (
                exc.status_code != 404
                or first in RESERVED
                or "." in leaf
                or scope["method"] not in {"GET", "HEAD"}
            ):
                raise
            response = await super().get_response("index.html", scope)
        response.headers["Content-Security-Policy"] = self.csp
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        )
        return response

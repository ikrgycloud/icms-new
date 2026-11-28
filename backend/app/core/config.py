import atexit
import os
import ssl
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

DEPLOYED = {"staging", "production"}


def https_url(value: str | None) -> bool:
    url = urlsplit(value or "")
    return bool(url.scheme == "https" and url.hostname and url.username is None and not url.fragment)


@lru_cache(maxsize=1)
def write_database_ca(pem: str) -> str:
    try:
        ssl.create_default_context(cadata=pem)
    except (ssl.SSLError, ValueError):
        raise ValueError("ICMS_DB_CA_PEM must contain a trusted CA certificate bundle") from None
    with NamedTemporaryFile(prefix="icms-db-ca-", suffix=".pem", mode="w", delete=False) as cert:
        cert.write(pem)
        path = Path(cert.name)
    atexit.register(path.unlink, missing_ok=True)
    return str(path)


def load_database_url() -> str:
    url, path = os.getenv("DATABASE_URL"), os.getenv("DATABASE_URL_FILE")
    if url is not None and path is not None:
        raise ValueError("Configure either DATABASE_URL or DATABASE_URL_FILE")
    if path is not None:
        try:
            url = Path(path).read_text().strip()
        except OSError:
            raise ValueError("Could not read DATABASE_URL_FILE") from None
    if url == "":
        raise ValueError("The database connection setting is empty")
    url = url or "sqlite:///icms.db"
    if pem := os.getenv("ICMS_DB_CA_PEM"):
        try:
            parsed = make_url(url)
        except ArgumentError:
            raise ValueError("The database connection setting is invalid") from None
        if parsed.drivername == "postgresql+psycopg":
            url = parsed.update_query_dict({"sslrootcert": write_database_ca(pem)}).render_as_string(
                hide_password=False
            )
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///icms.db"
    auth_mode: str = "local"
    environment: str = "development"
    public_origin: str | None = None
    oidc_issuer: str | None = None
    oidc_jwks_url: str | None = None
    oidc_audience: str | None = None
    oidc_client_id: str | None = None
    oidc_required_acr: str | None = None
    web_root: Path | None = None

    @property
    def deployed(self) -> bool:
        return self.environment in DEPLOYED

    def __post_init__(self):
        if self.environment not in {"development", "test", *DEPLOYED}:
            raise ValueError("ICMS_ENVIRONMENT must be development, test, staging or production")
        if self.public_origin:
            origin = urlsplit(self.public_origin)
            if (
                origin.scheme not in {"http", "https"}
                or not origin.hostname
                or origin.username is not None
                or origin.path
                or origin.query
                or origin.fragment
            ):
                raise ValueError("ICMS_PUBLIC_ORIGIN must be a canonical origin without a trailing slash")
        if self.auth_mode not in {"local", "oidc"}:
            raise ValueError("ICMS_AUTH_MODE must be local or oidc")
        if self.auth_mode == "oidc":
            if not https_url(self.oidc_issuer) or not https_url(self.oidc_jwks_url):
                raise ValueError("OIDC issuer and JWKS must be configured HTTPS URLs")
            if not self.oidc_audience or not self.oidc_required_acr:
                raise ValueError("OIDC audience and the provider's MFA ACR are required")
        if self.deployed:
            self.check_deployment()

    def check_deployment(self) -> None:
        if self.auth_mode != "oidc" or not https_url(self.public_origin) or not self.oidc_client_id:
            raise ValueError(
                "Deployed environments require OIDC, a browser client and an HTTPS public origin"
            )
        try:
            url = make_url(self.database_url)
        except ArgumentError:
            raise ValueError("The database connection setting is invalid") from None
        if (
            url.drivername != "postgresql+psycopg"
            or not url.host
            or not url.username
            or not url.database
            or url.query.get("sslmode") != "verify-full"
            or {"service", "host", "hostaddr", "user", "dbname"} & url.query.keys()
        ):
            raise ValueError("Deployed environments require a PostgreSQL server URI with sslmode=verify-full")

    @classmethod
    def load(cls):
        web_root = os.getenv("ICMS_WEB_ROOT")
        environment = os.getenv("ICMS_ENVIRONMENT", "development")
        return cls(
            database_url=load_database_url(),
            auth_mode=os.getenv("ICMS_AUTH_MODE", "oidc" if environment in DEPLOYED else "local"),
            environment=environment,
            public_origin=os.getenv("ICMS_PUBLIC_ORIGIN"),
            oidc_issuer=os.getenv("ICMS_OIDC_ISSUER"),
            oidc_jwks_url=os.getenv("ICMS_OIDC_JWKS_URL"),
            oidc_audience=os.getenv("ICMS_OIDC_AUDIENCE"),
            oidc_client_id=os.getenv("ICMS_OIDC_CLIENT_ID"),
            oidc_required_acr=os.getenv("ICMS_OIDC_REQUIRED_ACR"),
            web_root=Path(web_root) if web_root else None,
        )

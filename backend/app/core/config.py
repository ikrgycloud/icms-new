import os
from dataclasses import dataclass
from urllib.parse import urlsplit


def https_url(value: str | None) -> bool:
    url = urlsplit(value or "")
    return bool(url.scheme == "https" and url.hostname and not url.username and not url.fragment)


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

    def __post_init__(self):
        if self.environment not in {"development", "test", "staging", "production"}:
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
        if self.environment in {"staging", "production"}:
            if self.auth_mode != "oidc" or not https_url(self.public_origin):
                raise ValueError("Staging and production require OIDC and an HTTPS public origin")
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("Staging and production require PostgreSQL with the psycopg driver")
        if self.auth_mode not in {"local", "oidc"}:
            raise ValueError("ICMS_AUTH_MODE must be local or oidc")
        if self.auth_mode == "oidc":
            if not https_url(self.oidc_issuer) or not https_url(self.oidc_jwks_url):
                raise ValueError("OIDC issuer and JWKS must be configured HTTPS URLs")
            if not self.oidc_audience or not self.oidc_required_acr:
                raise ValueError("OIDC audience and the provider's MFA ACR are required")

    @classmethod
    def load(cls):
        return cls(
            database_url=os.getenv("DATABASE_URL", "sqlite:///icms.db"),
            auth_mode=os.getenv("ICMS_AUTH_MODE", "local"),
            environment=os.getenv("ICMS_ENVIRONMENT", "development"),
            public_origin=os.getenv("ICMS_PUBLIC_ORIGIN"),
            oidc_issuer=os.getenv("ICMS_OIDC_ISSUER"),
            oidc_jwks_url=os.getenv("ICMS_OIDC_JWKS_URL"),
            oidc_audience=os.getenv("ICMS_OIDC_AUDIENCE"),
            oidc_client_id=os.getenv("ICMS_OIDC_CLIENT_ID"),
            oidc_required_acr=os.getenv("ICMS_OIDC_REQUIRED_ACR"),
        )

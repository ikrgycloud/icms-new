"""Generate private, disposable release verification inputs."""

import json
import secrets
import sys
from pathlib import Path
from uuid import uuid4

root = Path(sys.argv[1])
origin = "https://app.icms.test:3453"
issuer = "https://idp.icms.test:3553/realms/icms-smoke"
subject = str(uuid4())
password = secrets.token_urlsafe(32)
otp = secrets.token_hex(20)
acr = "urn:icms:smoke:mfa"
passwords = {role: secrets.token_urlsafe(32) for role in ("admin", "migrator", "app")}
(root / "database.env").write_text(
    "POSTGRES_DB=icms\n"
    f"POSTGRES_PASSWORD={passwords['admin']}\n"
    f"ICMS_DB_MIGRATOR_PASSWORD={passwords['migrator']}\n"
    f"ICMS_DB_APP_PASSWORD={passwords['app']}\n"
)


def postgres_url(role: str) -> str:
    return f"postgresql+psycopg://icms_{role}:{passwords[role]}@database/icms?sslmode=verify-full"


# The AWS task definition uses this same environment-based CA path. The migration also exercises sslrootcert.
ca = (root / "ca.crt").read_text().rstrip()
(root / "runtime.env").write_text(
    f"DATABASE_URL={postgres_url('app')}\n"
    f"ICMS_DB_CA_PEM='{ca}'\n"
    f"ICMS_PUBLIC_ORIGIN={origin}\n"
    f"ICMS_OIDC_ISSUER={issuer}\n"
    f"ICMS_OIDC_JWKS_URL={issuer}/protocol/openid-connect/certs\n"
    f"ICMS_OIDC_CLIENT_ID=icms-web\nICMS_OIDC_AUDIENCE=icms-api\nICMS_OIDC_REQUIRED_ACR={acr}\n"
)
(root / "migration.env").write_text(f"DATABASE_URL={postgres_url('migrator')}&sslrootcert=/fixture/ca.crt\n")
(root / "account.json").write_text(json.dumps({"subject": subject, "password": password, "otp": otp}))


def execution(provider: str, priority: int, **fields) -> dict:
    return {"authenticator": provider, "priority": priority, "requirement": "REQUIRED", **fields}


realm = {
    "realm": "icms-smoke",
    "enabled": True,
    "sslRequired": "all",
    "accessTokenLifespan": 300,
    "browserFlow": "icms-smoke-browser",
    "attributes": {"acr.loa.map": json.dumps({acr: 2})},
    "authenticationFlows": [
        {
            "alias": "icms-smoke-browser",
            "providerId": "basic-flow",
            "topLevel": True,
            "builtIn": False,
            "authenticationExecutions": [
                execution("auth-username-password-form", 10),
                {
                    "flowAlias": "icms-smoke-otp",
                    "requirement": "CONDITIONAL",
                    "priority": 20,
                    "authenticatorFlow": True,
                },
            ],
        },
        {
            "alias": "icms-smoke-otp",
            "providerId": "basic-flow",
            "topLevel": False,
            "builtIn": False,
            "authenticationExecutions": [
                execution("conditional-level-of-authentication", 10, authenticatorConfig="icms-loa"),
                execution("auth-otp-form", 20),
            ],
        },
    ],
    "authenticatorConfig": [
        {"alias": "icms-loa", "config": {"loa-condition-level": "2", "loa-max-age": "300"}}
    ],
    "clients": [
        {
            "clientId": "icms-web",
            "enabled": True,
            "protocol": "openid-connect",
            "publicClient": True,
            "standardFlowEnabled": True,
            "directAccessGrantsEnabled": False,
            "redirectUris": [f"{origin}/auth/callback"],
            "webOrigins": [origin],
            "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": f"{origin}/"},
            "protocolMappers": [
                {
                    "name": "ICMS API audience",
                    "protocol": "openid-connect",
                    "protocolMapper": "oidc-audience-mapper",
                    "config": {
                        "included.custom.audience": "icms-api",
                        "access.token.claim": "true",
                        "id.token.claim": "false",
                    },
                }
            ],
        }
    ],
    "users": [
        {
            "id": subject,
            "username": "release-operator",
            "enabled": True,
            "emailVerified": True,
            "firstName": "Release",
            "lastName": "Operator",
            "email": "operator@example.com",
            "credentials": [
                {"type": "password", "value": password, "temporary": False},
                {
                    "type": "otp",
                    "secretData": json.dumps({"value": otp}),
                    "credentialData": json.dumps(
                        {"subType": "totp", "digits": 6, "period": 30, "counter": 0, "algorithm": "HmacSHA1"}
                    ),
                },
            ],
        }
    ],
}
(root / "realm.json").write_text(json.dumps(realm))

import hashlib
import secrets
from datetime import timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import case, delete, select

from backend.app.core.database import Database, insert_on_conflict, utcnow
from backend.app.identity.models import LoginBudget, LoginSession, User

COOKIE = "icms_session"
LIFETIME = timedelta(hours=8)
# Used for equivalent password work when an account does not exist.
ph = PasswordHasher()
DUMMY_HASH = ph.hash(secrets.token_urlsafe(32))


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def same_origin(request: Request, *, required: bool = False) -> None:
    origin = request.headers.get("origin")
    allowed = request.app.state.settings.public_origin or str(request.base_url).rstrip("/")
    if (origin or required) and origin != allowed:
        raise HTTPException(403, "This request must come from the application origin")


def is_local(request: Request) -> bool:
    return request.app.state.settings.auth_mode == "local"


def login_budget(session: Database, request: Request, username: str) -> None:
    window = int(utcnow().timestamp()) // 300
    host = request.client.host if request.client else "unknown"
    # Acquire the two counters in a stable order and commit before password verification.
    counters = sorted([(token_hash(f"host|{host}"), 40), (token_hash(f"account|{username}"), 10)])
    counts = []
    for key, maximum in counters:
        statement = insert_on_conflict(session, LoginBudget).values(key=key, window=window, attempts=1)
        same_window = LoginBudget.window == statement.excluded.window
        counts.append(
            (
                session.scalar(
                    statement.on_conflict_do_update(
                        index_elements=[LoginBudget.key],
                        set_={
                            "window": statement.excluded.window,
                            "attempts": case((same_window, LoginBudget.attempts + 1), else_=1),
                        },
                    ).returning(LoginBudget.attempts)
                ),
                maximum,
            )
        )
    session.commit()
    if any(attempts > limit for attempts, limit in counts):
        raise HTTPException(429, "Too many sign-in attempts", headers={"Retry-After": "300"})


def verify_password(user: User | None, password: str) -> bool:
    try:
        valid = ph.verify(user.password_hash if user else DUMMY_HASH, password)
    except VerificationError:
        return False
    return bool(user and user.active and valid)


def start_local_session(session: Database, request: Request, response: Response, user: User) -> None:
    existing = request.cookies.get(COOKIE)
    if existing:
        session.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(existing)))
    token = secrets.token_urlsafe(32)
    session.add(LoginSession(token_hash=token_hash(token), user_id=user.id, expires_at=utcnow() + LIFETIME))
    session.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        secure=(request.app.state.settings.public_origin or str(request.base_url)).startswith("https://"),
        samesite="strict",
        path="/api/v1",
    )


def verify_oidc(request: Request, session: Database, token: str) -> User | None:
    settings = request.app.state.settings
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") != "RS256" or not isinstance(kid, str) or not 0 < len(kid) <= 128:
            return None
        key = request.app.state.jwks.key_for(kid)
        if key is None:
            return None
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=settings.oidc_issuer,
            audience=settings.oidc_audience,
            options={"require": ["iss", "aud", "sub", "iat", "exp", "acr"]},
        )
        # Keycloak's access tokens identify themselves with typ=Bearer in the payload.
        if (
            claims.get("typ") != "Bearer"
            or claims["acr"] != settings.oidc_required_acr
            or (settings.oidc_client_id and claims.get("azp") != settings.oidc_client_id)
            or not 0 < claims["exp"] - claims["iat"] <= 900
        ):
            return None
    except (jwt.PyJWTError, TypeError, ValueError):
        return None
    return session.scalar(select(User).where(User.oidc_subject == claims["sub"], User.active.is_(True)))


def authenticated_user(request: Request, session: Database) -> User:
    user = None
    if is_local(request):
        token = request.cookies.get(COOKIE)
        if token:
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                same_origin(request, required=True)
            user = session.scalar(
                select(User)
                .join(LoginSession, LoginSession.user_id == User.id)
                .where(
                    LoginSession.token_hash == token_hash(token),
                    LoginSession.expires_at > utcnow(),
                    User.active.is_(True),
                )
            )
    else:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() == "bearer" and 0 < len(token) <= 8192:
            user = verify_oidc(request, session, token)
    if not user:
        raise HTTPException(401, "Sign in to continue")
    return user


AuthenticatedUser = Annotated[User, Depends(authenticated_user)]

"""HS256 access tokens with strict issuer, audience, type and claim validation."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from jwt import PyJWTError

from backend.app.core.config import Settings


class TokenValidationError(Exception):
    """A token failed validation; callers must return a generic response."""


def _key(settings: Settings) -> str:
    key = settings.jwt_secret_key.get_secret_value()
    if len(key) < 32:
        raise RuntimeError("JWT signing key is not configured with sufficient entropy")
    return key


def issue_access_token(
    subject: str,
    session_id: uuid.UUID,
    settings: Settings,
    *,
    is_demo: bool = False,
    now: datetime | None = None,
) -> str:
    issued = now or datetime.now(UTC)
    claims = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": subject,
        "sid": str(session_id),
        "jti": str(uuid.uuid4()),
        "typ": "access",
        "demo": is_demo,
        "iat": issued,
        "nbf": issued,
        "exp": issued + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, _key(settings), algorithm="HS256")


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    try:
        claims = jwt.decode(
            token,
            _key(settings),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["iss", "aud", "sub", "sid", "jti", "typ", "iat", "nbf", "exp"]},
        )
    except (PyJWTError, RuntimeError) as exc:
        raise TokenValidationError from exc
    if claims.get("typ") != "access" or not isinstance(claims.get("demo"), bool):
        raise TokenValidationError
    try:
        uuid.UUID(claims["sid"])
    except (ValueError, TypeError, KeyError) as exc:
        raise TokenValidationError from exc
    return claims


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_refresh_token() -> str:
    import secrets

    return secrets.token_urlsafe(48)

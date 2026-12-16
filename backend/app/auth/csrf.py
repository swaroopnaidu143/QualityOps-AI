"""Origin checks for endpoints that issue or consume browser cookies."""

from fastapi import HTTPException, Request

from backend.app.core.config import Settings


def require_trusted_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if not origin or origin.rstrip("/") not in settings.cors_origins:
        raise HTTPException(status_code=403, detail="Request origin is not allowed")

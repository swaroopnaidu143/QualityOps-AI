"""Login, refresh, logout, current user and restricted recruiter demo routes."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.csrf import require_trusted_origin
from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.auth_session import AuthSession
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.user import User
from backend.app.schemas.auth import AuthTokenResponse, LoginRequest, UserSummary
from backend.app.security.audit import record_audit
from backend.app.security.dependencies import get_current_principal
from backend.app.security.principal import Principal
from backend.app.security.rate_limit import enforce_rate_limit
from backend.app.services.auth_service import (
    authenticate,
    create_demo_session,
    revoke_all_sessions,
    revoke_session,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _set_refresh_cookie(response: Response, token: str, settings: Settings, *, max_age: int) -> None:
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=f"{settings.api_prefix}/auth",
        max_age=max_age,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.auth_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=f"{settings.api_prefix}/auth",
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    require_trusted_origin(request, settings)
    enforce_rate_limit(
        request,
        settings,
        operation="login",
        identity=payload.email,
        limit=settings.login_rate_limit,
    )
    result = authenticate(
        db,
        email=str(payload.email),
        password=payload.password,
        settings=settings,
        request_id=getattr(request.state, "request_id", None),
    )
    if result is None:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    _set_refresh_cookie(
        response,
        result.pop("refresh_token"),
        settings,
        max_age=settings.refresh_session_days * 86400,
    )
    return result


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    require_trusted_origin(request, settings)
    enforce_rate_limit(
        request,
        settings,
        operation="refresh",
        identity="browser",
        limit=settings.refresh_rate_limit,
    )
    token = request.cookies.get(settings.auth_cookie_name)
    result = rotate_refresh_token(
        db,
        raw_token=token,
        settings=settings,
        request_id=getattr(request.state, "request_id", None),
    )
    if result is None:
        _clear_refresh_cookie(response, settings)
        raise HTTPException(
            status_code=401,
            detail="Refresh session is invalid",
            headers={"Set-Cookie": response.headers["set-cookie"]},
        )
    _set_refresh_cookie(
        response,
        result.pop("refresh_token"),
        settings,
        max_age=settings.refresh_session_days * 86400,
    )
    return result


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    require_trusted_origin(request, settings)
    if principal.user_id is not None:
        revoke_session(
            db,
            session_id=principal.session_id,
            user_id=principal.user_id,
            request_id=getattr(request.state, "request_id", None),
        )
    else:
        session = db.get(AuthSession, principal.session_id)
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            record_audit(
                db,
                actor_user_id=None,
                action="auth.logout",
                resource_type="auth_session",
                resource_id=session.id,
                outcome="success",
                request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
    _clear_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    require_trusted_origin(request, settings)
    if principal.user_id is None or principal.is_demo:
        raise HTTPException(status_code=403, detail="This session cannot manage user sessions")
    revoke_all_sessions(db, user_id=principal.user_id, request_id=getattr(request.state, "request_id", None))
    _clear_refresh_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserSummary)
def me(principal: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> UserSummary:
    if principal.is_demo:
        return UserSummary(id=None, full_name="Demo Guest", email=None, role="VIEWER", is_demo=True)
    user = db.get(User, principal.user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return UserSummary(
        id=str(user.id),
        full_name=user.full_name,
        email=user.email,
        role=user.role.value,
        is_demo=False,
    )


@router.post("/demo", response_model=AuthTokenResponse)
def demo_session(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    if not settings.demo_enabled:
        raise HTTPException(status_code=404, detail="Demo access is unavailable")
    enforce_rate_limit(request, settings, operation="demo", identity="guest", limit=settings.demo_rate_limit)
    project = db.scalar(
        select(Project).where(
            Project.slug == settings.demo_project_slug,
            Project.is_demo_visible.is_(True),
            Project.status == ProjectStatus.ACTIVE,
        )
    )
    if project is None:
        raise HTTPException(status_code=503, detail="Demo data is not configured")
    result = create_demo_session(
        db,
        project=project,
        settings=settings,
        request_id=getattr(request.state, "request_id", None),
    )
    return result

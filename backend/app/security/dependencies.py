"""JWT authentication and reusable role/project access dependencies."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.auth.tokens import TokenValidationError, decode_access_token
from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.auth_session import AuthSession, SessionType
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.user import User, UserRole
from backend.app.security.audit import record_audit
from backend.app.security.principal import Principal

_bearer = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})


def get_current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        claims = decode_access_token(credentials.credentials, settings)
        session_id = uuid.UUID(claims["sid"])
    except (TokenValidationError, ValueError, TypeError):
        raise _unauthorized() from None
    auth_session = db.get(AuthSession, session_id)
    now = datetime.now(UTC)
    if auth_session is None or auth_session.revoked_at is not None or auth_session.expires_at <= now:
        raise _unauthorized()
    if auth_session.session_type == SessionType.DEMO:
        if (
            not settings.demo_enabled
            or auth_session.user_id is not None
            or claims["sub"] != "demo"
            or not claims["demo"]
            or auth_session.demo_project_id is None
        ):
            raise _unauthorized()
        project = db.get(Project, auth_session.demo_project_id)
        if project is None or not project.is_demo_visible or project.status != ProjectStatus.ACTIVE:
            raise _unauthorized()
        return Principal(session_id, None, UserRole.VIEWER, True, project.id)
    if (
        auth_session.session_type != SessionType.USER
        or auth_session.user_id is None
        or claims["demo"]
        or claims["sub"] != str(auth_session.user_id)
    ):
        raise _unauthorized()
    user = db.get(User, auth_session.user_id)
    if user is None or not user.is_active:
        raise _unauthorized()
    return Principal(session_id, user.id, user.role)


def require_roles(*roles: UserRole) -> Callable:
    def dependency(
        request: Request,
        principal: Principal = Depends(get_current_principal),
        db: Session = Depends(get_db),
    ) -> Principal:
        if principal.role not in roles:
            record_audit(
                db,
                actor_user_id=principal.user_id,
                action="authorization.role_denied",
                resource_type="route",
                resource_id=None,
                outcome="denied",
                request_id=getattr(request.state, "request_id", None),
                metadata={"role": principal.role.value, "reason": "insufficient_role"},
            )
            db.commit()
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return principal

    return dependency


def ensure_project_access(db: Session, principal: Principal, project_id: uuid.UUID, *, write: bool = False) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.status != ProjectStatus.ACTIVE:
        record_audit(
            db,
            actor_user_id=principal.user_id,
            action="authorization.project_denied",
            resource_type="project",
            resource_id=project_id,
            outcome="denied",
            request_id=None,
            metadata={"project_id": str(project_id), "reason": "not_found_or_inactive"},
        )
        db.commit()
        raise HTTPException(status_code=404, detail="Project not found")
    if principal.role == UserRole.ADMIN and not principal.is_demo:
        return project
    if principal.is_demo:
        if project.is_demo_visible and project.id == principal.demo_project_id and not write:
            return project
        record_audit(
            db,
            actor_user_id=None,
            action="authorization.project_denied",
            resource_type="project",
            resource_id=project_id,
            outcome="denied",
            request_id=None,
            metadata={"project_id": str(project_id), "reason": "demo_scope"},
        )
        db.commit()
        raise HTTPException(status_code=404, detail="Project not found")
    membership = db.scalar(
        select(ProjectMembership.id).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == principal.user_id,
        )
    )
    if membership is None:
        record_audit(
            db,
            actor_user_id=principal.user_id,
            action="authorization.project_denied",
            resource_type="project",
            resource_id=project_id,
            outcome="denied",
            request_id=None,
            metadata={"project_id": str(project_id), "reason": "membership_required"},
        )
        db.commit()
        raise HTTPException(status_code=404, detail="Project not found")
    if write and principal.role != UserRole.ENGINEER:
        record_audit(
            db,
            actor_user_id=principal.user_id,
            action="authorization.project_denied",
            resource_type="project",
            resource_id=project_id,
            outcome="denied",
            request_id=None,
            metadata={"project_id": str(project_id), "reason": "write_forbidden"},
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    return project


def allowed_project_ids(db: Session, principal: Principal) -> list[uuid.UUID] | None:
    if principal.role == UserRole.ADMIN and not principal.is_demo:
        return None
    if principal.is_demo:
        return [principal.demo_project_id] if principal.demo_project_id else []
    return list(db.scalars(select(ProjectMembership.project_id).where(ProjectMembership.user_id == principal.user_id)))

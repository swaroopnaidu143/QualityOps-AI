"""Administrator-only user and project-membership APIs."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.user import UserRole
from backend.app.schemas.user import MembershipRead, UserCreate, UserPage, UserRead, UserUpdate
from backend.app.security.dependencies import require_roles
from backend.app.security.principal import Principal
from backend.app.security.rate_limit import enforce_rate_limit
from backend.app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])
admin_only = require_roles(UserRole.ADMIN)


def _rate(request: Request, principal: Principal, settings: Settings) -> None:
    enforce_rate_limit(
        request,
        settings,
        operation="admin",
        identity=str(principal.user_id),
        limit=settings.admin_rate_limit,
    )


@router.get("", response_model=UserPage)
def list_users(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=160),
    role: UserRole | None = None,
    active: bool | None = None,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserPage:
    _rate(request, principal, settings)
    rows, total = UserService(db).list_users(limit=limit, offset=offset, search=search, role=role, active=active)
    return UserPage(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserRead:
    _rate(request, principal, settings)
    return UserService(db).create_user(
        payload, actor_id=principal.user_id, request_id=getattr(request.state, "request_id", None)
    )


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserRead:
    _rate(request, principal, settings)
    return UserService(db).get_user(user_id)


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    request: Request,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserRead:
    _rate(request, principal, settings)
    return UserService(db).update_user(
        user_id,
        payload,
        actor_id=principal.user_id,
        request_id=getattr(request.state, "request_id", None),
    )


@router.put(
    "/{user_id}/projects/{project_id}",
    response_model=MembershipRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_project(
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MembershipRead:
    _rate(request, principal, settings)
    return UserService(db).assign_project(
        user_id,
        project_id,
        actor_id=principal.user_id,
        request_id=getattr(request.state, "request_id", None),
    )


@router.delete("/{user_id}/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project(
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    _rate(request, principal, settings)
    UserService(db).remove_project(
        user_id,
        project_id,
        actor_id=principal.user_id,
        request_id=getattr(request.state, "request_id", None),
    )

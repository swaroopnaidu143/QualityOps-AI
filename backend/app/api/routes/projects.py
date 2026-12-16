"""Project API with database-backed role and membership authorization."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import DuplicateProjectError
from backend.app.db.session import get_db
from backend.app.models.project import ProjectStatus
from backend.app.models.user import UserRole
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.schemas.project import ProjectCreate, ProjectPage, ProjectRead, ProjectUpdate
from backend.app.security.audit import record_audit
from backend.app.security.dependencies import (
    allowed_project_ids,
    ensure_project_access,
    get_current_principal,
    require_roles,
)
from backend.app.security.principal import Principal
from backend.app.security.rate_limit import enforce_rate_limit
from backend.app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])
admin_only = require_roles(UserRole.ADMIN)


def get_project_service(db: Session = Depends(get_db)) -> ProjectService:
    return ProjectService(ProjectRepository(db))


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    request: Request,
    principal: Principal = Depends(admin_only),
    service: ProjectService = Depends(get_project_service),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectRead:
    enforce_rate_limit(
        request,
        settings,
        operation="admin",
        identity=str(principal.user_id),
        limit=settings.admin_rate_limit,
    )
    try:
        project = service.create(payload)
    except DuplicateProjectError as exc:
        raise HTTPException(status_code=409, detail="A project with this slug already exists") from exc
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="project.create",
        resource_type="project",
        resource_id=project.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
        metadata={"changed_fields": ["name", "slug", "is_demo_visible"]},
    )
    db.commit()
    return project


@router.get("", response_model=ProjectPage)
def list_projects(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=120),
    project_status: ProjectStatus | None = Query(None, alias="status"),
    principal: Principal = Depends(get_current_principal),
    service: ProjectService = Depends(get_project_service),
    db: Session = Depends(get_db),
) -> ProjectPage:
    ids = allowed_project_ids(db, principal)
    items, total = service.list(limit=limit, offset=offset, search=search, status=project_status, project_ids=ids)
    return ProjectPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    service: ProjectService = Depends(get_project_service),
    db: Session = Depends(get_db),
) -> ProjectRead:
    ensure_project_access(db, principal, project_id)
    project = service.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectRead.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    request: Request,
    principal: Principal = Depends(admin_only),
    service: ProjectService = Depends(get_project_service),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectRead:
    enforce_rate_limit(
        request,
        settings,
        operation="admin",
        identity=str(principal.user_id),
        limit=settings.admin_rate_limit,
    )
    project = service.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        updated = service.update(project, payload)
    except DuplicateProjectError as exc:
        raise HTTPException(status_code=409, detail="A project with this slug already exists") from exc
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="project.update",
        resource_type="project",
        resource_id=project.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
        metadata={"changed_fields": list(payload.model_fields_set)},
    )
    db.commit()
    return updated


@router.delete("/{project_id}", response_model=ProjectRead)
def archive_project(
    project_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(admin_only),
    service: ProjectService = Depends(get_project_service),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProjectRead:
    enforce_rate_limit(
        request,
        settings,
        operation="admin",
        identity=str(principal.user_id),
        limit=settings.admin_rate_limit,
    )
    project = service.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    archived = service.archive(project)
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="project.archive",
        resource_type="project",
        resource_id=project.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return archived

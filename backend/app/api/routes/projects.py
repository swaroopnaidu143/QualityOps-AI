"""Development-only PostgreSQL-backed project CRUD API."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import DuplicateProjectError
from backend.app.db.session import get_db
from backend.app.models.project import Project, ProjectStatus
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.schemas.project import ProjectCreate, ProjectPage, ProjectRead, ProjectUpdate
from backend.app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


def get_project_service(db: Session = Depends(get_db)) -> ProjectService:
    return ProjectService(ProjectRepository(db))


def require_local_development(settings: Settings = Depends(get_settings)) -> None:
    if settings.app_env != "development":
        raise HTTPException(status_code=404, detail="Project management is not enabled")


def resolve_project(project_id: uuid.UUID, service: ProjectService) -> Project:
    project = service.get(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_local_development)],
)
def create_project(
    payload: ProjectCreate, service: ProjectService = Depends(get_project_service)
) -> ProjectRead:
    try:
        return service.create(payload)
    except DuplicateProjectError as exc:
        raise HTTPException(
            status_code=409, detail="A project with this slug already exists"
        ) from exc


@router.get("", response_model=ProjectPage, dependencies=[Depends(require_local_development)])
def list_projects(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    search: str | None = Query(None, max_length=120),
    project_status: ProjectStatus | None = Query(None, alias="status"),
    service: ProjectService = Depends(get_project_service),
) -> ProjectPage:
    items, total = service.list(limit=limit, offset=offset, search=search, status=project_status)
    return ProjectPage(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/{project_id}", response_model=ProjectRead, dependencies=[Depends(require_local_development)]
)
def get_project(
    project_id: uuid.UUID, service: ProjectService = Depends(get_project_service)
) -> ProjectRead:
    return ProjectRead.model_validate(resolve_project(project_id, service))


@router.patch(
    "/{project_id}", response_model=ProjectRead, dependencies=[Depends(require_local_development)]
)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    service: ProjectService = Depends(get_project_service),
) -> ProjectRead:
    project = resolve_project(project_id, service)
    try:
        return service.update(project, payload)
    except DuplicateProjectError as exc:
        raise HTTPException(
            status_code=409, detail="A project with this slug already exists"
        ) from exc


@router.delete(
    "/{project_id}", response_model=ProjectRead, dependencies=[Depends(require_local_development)]
)
def archive_project(
    project_id: uuid.UUID, service: ProjectService = Depends(get_project_service)
) -> ProjectRead:
    return service.archive(resolve_project(project_id, service))

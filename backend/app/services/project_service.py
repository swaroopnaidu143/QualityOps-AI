"""Project rules and slug normalization."""

import uuid

from backend.app.models.project import Project, ProjectStatus
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.schemas.project import ProjectCreate, ProjectUpdate, make_slug


class ProjectService:
    def __init__(self, repository: ProjectRepository) -> None:
        self.repository = repository

    def create(self, payload: ProjectCreate) -> Project:
        return self.repository.create(
            name=payload.name,
            slug=payload.slug or make_slug(payload.name),
            description=payload.description,
            is_demo_visible=payload.is_demo_visible,
        )

    def get(self, project_id: uuid.UUID) -> Project | None:
        return self.repository.get(project_id)

    def list(
        self,
        *,
        limit: int,
        offset: int,
        search: str | None,
        status: ProjectStatus | None,
        project_ids: list[uuid.UUID] | None = None,
    ) -> tuple[list[Project], int]:
        return self.repository.list(limit=limit, offset=offset, search=search, status=status, project_ids=project_ids)

    def update(self, project: Project, payload: ProjectUpdate) -> Project:
        values = payload.model_dump(exclude_unset=True)
        if values.get("name") and "slug" not in values:
            values["slug"] = make_slug(str(values["name"]))
        return self.repository.update(project, values)

    def archive(self, project: Project) -> Project:
        return self.repository.archive(project)

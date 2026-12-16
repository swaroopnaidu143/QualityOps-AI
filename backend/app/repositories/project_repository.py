"""PostgreSQL-backed project queries and writes."""

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.exceptions import DuplicateProjectError
from backend.app.models.project import Project, ProjectStatus


class ProjectRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, *, name: str, slug: str, description: str | None, is_demo_visible: bool = False) -> Project:
        project = Project(name=name, slug=slug, description=description, is_demo_visible=is_demo_visible)
        self.session.add(project)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicateProjectError from exc
        self.session.refresh(project)
        return project

    def get(self, project_id: uuid.UUID) -> Project | None:
        return self.session.get(Project, project_id)

    def list(
        self,
        *,
        limit: int,
        offset: int,
        search: str | None,
        status: ProjectStatus | None,
        project_ids: list[uuid.UUID] | None = None,
    ) -> tuple[list[Project], int]:
        query = select(Project)
        count_query = select(func.count()).select_from(Project)
        if project_ids is not None:
            query, count_query = (
                query.where(Project.id.in_(project_ids)),
                count_query.where(Project.id.in_(project_ids)),
            )
        if search:
            pattern = f"%{search.strip()}%"
            condition = or_(Project.name.ilike(pattern), Project.slug.ilike(pattern))
            query, count_query = query.where(condition), count_query.where(condition)
        if status:
            query, count_query = (
                query.where(Project.status == status),
                count_query.where(Project.status == status),
            )
        total = self.session.scalar(count_query) or 0
        rows = list(self.session.scalars(query.order_by(Project.created_at.desc()).limit(limit).offset(offset)))
        return rows, total

    def update(self, project: Project, values: dict[str, object]) -> Project:
        for key, value in values.items():
            setattr(project, key, value)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicateProjectError from exc
        self.session.refresh(project)
        return project

    def archive(self, project: Project) -> Project:
        project.status = ProjectStatus.ARCHIVED
        self.session.commit()
        self.session.refresh(project)
        return project

"""API tests use in-memory service doubles; no database is silently substituted."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.api.routes import health, projects
from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.models.project import ProjectStatus


class FakeProjectService:
    def __init__(self):
        self.items = {}
        self.duplicate = False

    def create(self, payload):
        slug = payload.slug or payload.name.lower().replace(" ", "-")
        if self.duplicate or any(row.slug == slug for row in self.items.values()):
            from backend.app.core.exceptions import DuplicateProjectError

            raise DuplicateProjectError()
        now = datetime.now(UTC)
        row = SimpleNamespace(
            id=uuid.uuid4(),
            name=payload.name,
            slug=slug,
            description=payload.description,
            status=ProjectStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        self.items[row.id] = row
        return row

    def get(self, project_id):
        return self.items.get(project_id)

    def list(self, *, limit, offset, search, status):
        rows = list(self.items.values())
        if status:
            rows = [row for row in rows if row.status == status]
        if search:
            rows = [
                row
                for row in rows
                if search.lower() in row.name.lower() or search.lower() in row.slug
            ]
        return rows[offset : offset + limit], len(rows)

    def update(self, project, payload):
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(project, key, value)
        if payload.name and not payload.slug:
            project.slug = payload.name.lower().replace(" ", "-")
        project.updated_at = datetime.now(UTC)
        return project

    def archive(self, project):
        project.status = ProjectStatus.ARCHIVED
        project.updated_at = datetime.now(UTC)
        return project


class FakeDB:
    def __init__(self):
        self.fail = False
        self.rolled_back = False

    def execute(self, statement):
        if self.fail:
            raise RuntimeError("database is unavailable")
        return 1

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


class FakeRedis:
    fail = False

    def ping(self):
        if self.fail:
            raise ConnectionError("unavailable")
        return True

    def close(self):
        pass


@pytest.fixture
def service():
    return FakeProjectService()


@pytest.fixture
def fake_db():
    return FakeDB()


@pytest.fixture
def fake_redis(monkeypatch):
    instance = FakeRedis()
    FakeRedis.fail = False
    monkeypatch.setattr(health.redis.Redis, "from_url", lambda *args, **kwargs: instance)
    return instance


@pytest.fixture
def client(service, fake_db, fake_redis):
    app = create_app(Settings(_env_file=None, APP_ENV="development"))
    app.dependency_overrides[projects.get_project_service] = lambda: service

    def db_dependency():
        yield fake_db

    app.dependency_overrides[health.get_db] = db_dependency
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, APP_ENV="development")
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def project_payload():
    return {"name": "  Sample Project  ", "description": "  controlled test  "}

"""API tests use in-memory service doubles; no database is silently substituted."""

import os
import secrets
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.api.routes import health, projects
from backend.app.auth.passwords import hash_password
from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.models.project import ProjectStatus
from backend.app.models.user import User, UserRole
from backend.app.security.dependencies import get_current_principal
from backend.app.security.principal import Principal

_test_settings = Settings()
_test_database_url = _test_settings.database_url.set(database="qualityops_test")
os.environ.setdefault("QUALITYOPS_TEST_DATABASE_URL", _test_database_url.render_as_string(hide_password=False))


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
            is_demo_visible=payload.is_demo_visible,
            status=ProjectStatus.ACTIVE,
            created_at=now,
            updated_at=now,
        )
        self.items[row.id] = row
        return row

    def get(self, project_id):
        return self.items.get(project_id)

    def list(self, *, limit, offset, search, status, project_ids=None):
        rows = list(self.items.values())
        if project_ids is not None:
            rows = [row for row in rows if row.id in project_ids]
        if status:
            rows = [row for row in rows if row.status == status]
        if search:
            rows = [row for row in rows if search.lower() in row.name.lower() or search.lower() in row.slug]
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

    def get(self, model, row_id):
        return next((item for item in getattr(self, "projects", {}).values() if item.id == row_id), None)

    def add(self, item):
        pass

    def flush(self):
        pass

    def commit(self):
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
def client(service, fake_db, fake_redis, monkeypatch):
    app = create_app(Settings(_env_file=None, APP_ENV="development"))
    app.dependency_overrides[projects.get_project_service] = lambda: service

    def db_dependency():
        yield fake_db

    app.dependency_overrides[health.get_db] = db_dependency
    fake_db.projects = service.items
    app.dependency_overrides[get_current_principal] = lambda: Principal(uuid.uuid4(), uuid.uuid4(), UserRole.ADMIN)
    import backend.app.api.routes.projects as project_routes
    import backend.app.api.routes.users as user_routes

    monkeypatch.setattr(project_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(user_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, APP_ENV="development")
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def project_payload():
    return {"name": "  Sample Project  ", "description": "  controlled test  "}


@pytest.fixture
def stage2_client(monkeypatch):
    """Real PostgreSQL/API integration client isolated by an outer rollback transaction."""
    from backend.app.api.routes import audit_logs as audit_routes
    from backend.app.api.routes import auth as auth_routes
    from backend.app.api.routes import projects as project_routes
    from backend.app.api.routes import users as user_routes
    from backend.app.main import create_app

    test_settings = Settings(
        _env_file=None,
        APP_ENV="development",
        POSTGRES_DB="qualityops_test",
        JWT_SECRET_KEY=SecretStr(secrets.token_urlsafe(64)),
        DEMO_ENABLED=False,
    )
    engine = create_engine(_test_database_url, pool_pre_ping=True)
    connection = engine.connect()
    transaction = connection.begin()
    factory = sessionmaker(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint")

    def db_dependency():
        db = factory()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = db_dependency
    monkeypatch.setattr(auth_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(project_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(user_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(audit_routes, "enforce_rate_limit", lambda *args, **kwargs: None)
    with factory() as db:
        admin = User(
            full_name="Integration Admin",
            email=f"admin-{uuid.uuid4()}@example.com",
            password_hash=hash_password("Valid-passphrase-42!"),
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.flush()
        admin_email = admin.email
        admin_id = str(admin.id)
        db.commit()
    with TestClient(app) as client:
        client.admin_email = admin_email
        client.admin_id = admin_id
        client.admin_password = "Valid-passphrase-42!"
        client.stage2_factory = factory
        client.stage2_settings = test_settings
        yield client
    transaction.rollback()
    connection.close()
    engine.dispose()
    app.dependency_overrides.clear()

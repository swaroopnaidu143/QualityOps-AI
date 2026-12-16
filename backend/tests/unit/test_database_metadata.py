"""Metadata and transaction unit tests; no real database is substituted."""

import uuid

from sqlalchemy import ForeignKey

from backend.app.db import session
from backend.app.models.project import Project
from backend.app.models.test_environment import EnvironmentType, TestEnvironment
from backend.app.schemas.test_environment import TestEnvironmentCreate as EnvironmentCreateSchema


def test_project_slug_has_unique_constraint():
    assert any(
        c.__class__.__name__ == "UniqueConstraint" and "slug" in c.columns.keys() for c in Project.__table__.constraints
    )


def test_project_has_uuid_primary_key():
    column = Project.__table__.c.id
    assert column.primary_key and str(column.type).lower() == "uuid"


def test_environment_has_project_foreign_key():
    column = TestEnvironment.__table__.c.project_id
    assert any(isinstance(item, ForeignKey) and item.ondelete == "CASCADE" for item in column.foreign_keys)


def test_environment_name_unique_per_project():
    constraint = next(
        c
        for c in TestEnvironment.__table__.constraints
        if c.__class__.__name__ == "UniqueConstraint" and set(c.columns.keys()) == {"project_id", "name"}
    )
    assert {column.name for column in constraint.columns} == {"project_id", "name"}


def test_url_storage_has_no_fetch_helper():
    assert not hasattr(TestEnvironment, "fetch_base_url")


def test_controlled_environment_accepts_localhost():
    target = EnvironmentCreateSchema(
        project_id=uuid.uuid4(),
        name="Local",
        environment_type=EnvironmentType.LOCAL,
        base_url="http://127.0.0.1:8200",
    )
    assert target.base_url.host == "127.0.0.1"


def test_controlled_environment_rejects_public_host():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        EnvironmentCreateSchema(
            project_id=uuid.uuid4(),
            name="Public",
            environment_type=EnvironmentType.STAGING,
            base_url="https://example.com",
        )


def test_controlled_environment_rejects_embedded_credentials():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        EnvironmentCreateSchema(
            project_id=uuid.uuid4(),
            name="Credentials",
            environment_type=EnvironmentType.LOCAL,
            base_url="http://user:password@localhost:8200",
        )


def test_session_dependency_rolls_back_and_closes_on_error(monkeypatch):
    class BrokenSession:
        rolled_back = False
        closed = False

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    instance = BrokenSession()
    monkeypatch.setattr(session, "SessionLocal", lambda: instance)
    generator = session.get_db()
    next(generator)
    try:
        generator.throw(RuntimeError("test"))
    except RuntimeError:
        pass
    assert instance.rolled_back and instance.closed

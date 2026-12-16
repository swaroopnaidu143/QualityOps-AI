"""PostgreSQL integration checks against an explicitly dedicated test database."""

import os
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

TEST_DATABASE_URL = os.getenv("QUALITYOPS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="Set QUALITYOPS_TEST_DATABASE_URL to an explicitly dedicated PostgreSQL test database.",
)


@pytest.fixture
def dedicated_engine():
    assert TEST_DATABASE_URL is not None
    assert "qualityops_test" in TEST_DATABASE_URL.rsplit("/", 1)[-1].lower()
    engine = create_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )
    try:
        yield engine
    finally:
        engine.dispose()


def test_dedicated_postgres_is_reachable(dedicated_engine):
    with dedicated_engine.connect() as connection:
        assert connection.scalar(text("SELECT 1")) == 1


def test_migration_created_expected_tables_and_constraints(dedicated_engine):
    inspector = inspect(dedicated_engine)
    assert {
        "alembic_version",
        "projects",
        "test_environments",
        "users",
        "auth_sessions",
        "project_memberships",
        "audit_logs",
        "test_cases",
        "test_suites",
        "test_suite_cases",
        "test_plans",
        "test_plan_suites",
        "test_runs",
        "test_results",
    } <= set(inspector.get_table_names())
    project_constraints = inspector.get_unique_constraints("projects")
    environment_constraints = inspector.get_unique_constraints("test_environments")
    assert any(c["column_names"] == ["slug"] for c in project_constraints)
    assert any(c["column_names"] == ["project_id", "name"] for c in environment_constraints)
    assert inspector.get_foreign_keys("test_environments")[0]["referred_table"] == "projects"
    check_names = {item["name"] for item in inspector.get_check_constraints("projects")}
    assert check_names == {
        "ck_projects_name_length",
        "ck_projects_slug_length",
        "ck_projects_status_values",
    }
    with dedicated_engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20261216_0003"


def test_project_and_environment_integrity_constraints(dedicated_engine):
    project_id = uuid.uuid4()
    environment_id = uuid.uuid4()
    with dedicated_engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                text(
                    "INSERT INTO projects (id, name, slug, status) VALUES (:id, 'Integration Sample', :slug, 'active')"
                ),
                {"id": project_id, "slug": f"integration-{project_id}"},
            )
            duplicate = connection.begin_nested()
            with pytest.raises(IntegrityError):
                connection.execute(
                    text("INSERT INTO projects (id, name, slug, status) VALUES (:id, 'Duplicate', :slug, 'active')"),
                    {"id": uuid.uuid4(), "slug": f"integration-{project_id}"},
                )
            duplicate.rollback()

            bad_fk = connection.begin_nested()
            with pytest.raises(IntegrityError):
                connection.execute(
                    text(
                        "INSERT INTO test_environments "
                        "(id, project_id, name, environment_type, base_url) "
                        "VALUES (:id, :project_id, 'Bad FK', 'local', 'http://localhost')"
                    ),
                    {"id": uuid.uuid4(), "project_id": uuid.uuid4()},
                )
            bad_fk.rollback()

            values = {
                "id": environment_id,
                "project_id": project_id,
                "name": "Local",
            }
            statement = text(
                "INSERT INTO test_environments "
                "(id, project_id, name, environment_type, base_url) "
                "VALUES (:id, :project_id, :name, 'local', 'http://localhost:8200')"
            )
            connection.execute(statement, values)
            duplicate_env = connection.begin_nested()
            with pytest.raises(IntegrityError):
                connection.execute(
                    statement,
                    {"id": uuid.uuid4(), "project_id": project_id, "name": "Local"},
                )
            duplicate_env.rollback()
        finally:
            transaction.rollback()

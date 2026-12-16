"""Executive dashboard authorization and sourcing on isolated PostgreSQL."""

from datetime import UTC, datetime, timedelta

from backend.app.models.test_run import RunSource, RunStatus, TestRun
from backend.tests.integration.test_stage2_api import login

PATH = "/api/v1/dashboard/overview"


def workspace(client, token, name, *, demo=False):
    headers = {"Authorization": f"Bearer {token}"}
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": name, "is_demo_visible": demo},
    )
    assert project.status_code == 201
    item = project.json()
    suite = client.post(
        "/api/v1/test-suites",
        headers=headers,
        json={"name": "Dashboard fixture", "project_id": item["id"]},
    )
    assert suite.status_code == 201
    return item, suite.json()


def record(client, project, suite, *, source, offset=0, engine="API"):
    import uuid

    with client.stage2_factory.begin() as db:
        db.add(
            TestRun(
                project_id=uuid.UUID(project["id"]),
                suite_id=uuid.UUID(suite["id"]),
                status=RunStatus.COMPLETED,
                source=source,
                created_at=datetime.now(UTC) - timedelta(days=offset),
                duration_ms=1250,
                engine_type=engine,
            )
        )


def test_overview_rejects_anonymous_request(stage2_client):
    assert stage2_client.get(PATH).status_code == 401


def test_overview_authorizes_projects_and_applies_date_and_source(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project, suite = workspace(stage2_client, token, "Dashboard date tests")
    other, other_suite = workspace(stage2_client, token, "Dashboard other project")
    record(stage2_client, project, suite, source=RunSource.EXECUTION, offset=1)
    record(stage2_client, project, suite, source=RunSource.EXECUTION, offset=10)
    record(stage2_client, project, suite, source=RunSource.SYNTHETIC)
    record(stage2_client, project, suite, source=RunSource.EXECUTION, engine="CHECKOUT_DEFECT")
    record(stage2_client, other, other_suite, source=RunSource.EXECUTION)
    response = stage2_client.get(PATH, params={"project_id": project["id"], "days": 7}, headers=headers)
    assert response.status_code == 200
    result = response.json()
    assert result["executions"] == 1 and result["average_duration_ms"] == 1250
    assert result["engines"] == [{"name": "API", "value": 1}]
    assert result["pass_percentage"] is None and result["data_quality"] is None
    assert len(result["trend"]) == len(result["recent_executions"]) == 1
    assert result["recent_executions"][0]["project_id"] == project["id"]
    assert stage2_client.get(PATH, params={"days": 0}, headers=headers).status_code == 422


def test_overview_demo_only_returns_synthetic_project_history(stage2_client):
    token = login(stage2_client)
    demo, demo_suite = workspace(stage2_client, token, "Scoped Demo Dashboard", demo=True)
    private, private_suite = workspace(stage2_client, token, "Private Dashboard")
    stage2_client.stage2_settings.demo_enabled = True
    stage2_client.stage2_settings.demo_project_slug = demo["slug"]
    record(stage2_client, demo, demo_suite, source=RunSource.SYNTHETIC)
    record(stage2_client, demo, demo_suite, source=RunSource.EXECUTION)
    record(stage2_client, private, private_suite, source=RunSource.SYNTHETIC)
    guest = stage2_client.post("/api/v1/auth/demo")
    assert guest.status_code == 200
    headers = {"Authorization": f"Bearer {guest.json()['access_token']}"}
    result = stage2_client.get(PATH, headers=headers).json()
    assert result["synthetic"] and result["executions"] == 1
    assert result["recent_executions"][0]["project_id"] == demo["id"]
    assert result["active_workers"] is None and result["open_defects"] is None
    assert result["worker_queues"] == [] and result["recent_defects"] == []
    assert stage2_client.get(PATH, params={"project_id": private["id"]}, headers=headers).status_code == 404
    legacy = stage2_client.get("/api/v1/test-runs", headers=headers).json()
    assert legacy["total"] == 1 and legacy["items"][0]["is_synthetic"]
    summary = stage2_client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert summary["actual"]["run_count"] == 0 and summary["synthetic_demo"]["run_count"] == 1

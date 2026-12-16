"""Real PostgreSQL authorization, AI review, safe exports and production auth contracts."""

import uuid

from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.main import create_app
from backend.app.models.test_run import ResultStatus, RunStatus, TestResult, TestRun
from backend.tests.integration.test_stage2_api import login

BASE = "/api/v1"


def workspace(client, *, demo=False):
    live = get_settings()
    client.stage2_settings.redis_host = live.redis_host
    client.stage2_settings.redis_port = live.redis_port
    client.stage2_settings.redis_password = live.redis_password
    headers = {"Authorization": f"Bearer {login(client)}"}
    result = client.post(
        f"{BASE}/projects",
        headers=headers,
        json={"name": f"Release fixture {uuid.uuid4().hex[:8]}", "is_demo_visible": demo},
    )
    assert result.status_code == 201
    return headers, result.json()


def test_engineer_review_persists_provenance_and_creates_only_drafts(stage2_client):
    client = stage2_client
    headers, project = workspace(client)
    request = {"project_id": project["id"], "requirement": "Validate checkout discounts and missing coupon values."}
    created = client.post(f"{BASE}/insights/test-generation", headers=headers, json=request)
    assert created.status_code == 201, created.text
    record = created.json()
    assert record["provider"] == "offline" and record["state"] == "PENDING"
    assert client.get(f"{BASE}/test-cases", headers=headers, params={"project_id": project["id"]}).json()["total"] == 0
    approval = f"{BASE}/insights/{record['id']}/approve"
    reviewed = client.post(approval, headers=headers, json=record["output"])
    assert reviewed.status_code == 200
    assert reviewed.json()["reviewed_at"] is not None
    cases = client.get(f"{BASE}/test-cases", headers=headers, params={"project_id": project["id"]}).json()
    assert len(cases["items"]) == 4 and all(row["status"] == "DRAFT" for row in cases["items"])
    assert client.post(approval, headers=headers, json=record["output"]).status_code == 409


def test_failure_analysis_uses_stored_result_reference_without_raw_text(stage2_client):
    headers, project = workspace(stage2_client)
    suite = stage2_client.post(
        f"{BASE}/test-suites", headers=headers, json={"project_id": project["id"], "name": "Release analysis fixture"}
    ).json()
    with stage2_client.stage2_factory.begin() as db:
        run = TestRun(project_id=uuid.UUID(project["id"]), suite_id=uuid.UUID(suite["id"]), status=RunStatus.FAILED)
        db.add(run)
        db.flush()
        result = TestResult(
            test_run_id=run.id,
            test_case_version=1,
            test_case_snapshot={"title": "Fixture"},
            status=ResultStatus.FAILED,
            expected_result="Fixture outcome",
            actual_result="PRIVATE_SENTINEL",
            failure_category="ASSERTION",
        )
        db.add(result)
        db.flush()
        result_id = str(result.id)
    analysis = stage2_client.post(f"{BASE}/insights/failure-analysis", headers=headers, json={"result_id": result_id})
    assert analysis.status_code == 201
    assert analysis.json()["result_id"] == result_id and analysis.json()["output"]["hypothesis"]
    assert "PRIVATE_SENTINEL" not in analysis.text


def test_recruiter_ai_mutation_reports_and_monitoring_boundaries(stage2_client):
    client = stage2_client
    _, demo = workspace(client, demo=True)
    client.stage2_settings.demo_enabled = True
    client.stage2_settings.demo_project_slug = demo["slug"]
    response = client.post(f"{BASE}/auth/demo")
    assert response.status_code == 200
    guest = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.get(f"{BASE}/insights/examples", headers=guest).status_code == 200
    assert client.post(
        f"{BASE}/insights/test-generation",
        headers=guest,
        json={
            "project_id": demo["id"],
            "requirement": "Test the sale checkout",
        },
    ).status_code in (403, 404)
    assert client.get(f"{BASE}/insights", headers=guest).json()["total"] == 0
    assert client.get(f"{BASE}/monitoring/summary", headers=guest).status_code == 403
    assert client.get(f"{BASE}/reports/readiness/csv", headers=guest).status_code == 404
    report = client.get(f"{BASE}/reports/data-quality/html", headers=guest)
    assert report.status_code == 200 and "sandbox" in report.headers["content-security-policy"]
    assert "541909" in report.text and "source_sha256" not in report.text


def test_csv_and_html_escape_evidence_values(stage2_client):
    headers, project = workspace(stage2_client)
    response = stage2_client.post(
        f"{BASE}/defects",
        headers=headers,
        json={
            "project_id": project["id"],
            "title": "=<script>alert(1)</script>",
            "description": "Test fixture",
        },
    )
    assert response.status_code == 201
    for file_type, expected in (("csv", "'=<script>"), ("html", "=&lt;script&gt;")):
        exported = stage2_client.get(
            f"{BASE}/reports/defects/{file_type}", headers=headers, params={"project_id": project["id"]}
        )
        assert exported.status_code == 200
        assert expected in exported.text
        assert "attachment" in exported.headers["content-disposition"]
        if file_type == "html":
            assert "<script>" not in exported.text


def test_production_cors_is_exact_and_refresh_cookie_requires_https():
    settings = Settings(_env_file=None, APP_ENV="production", PUBLIC_ORIGIN="https://qualityops.example")
    assert settings.cookie_secure
    from fastapi import Response

    from backend.app.api.routes.auth import _set_refresh_cookie

    response = Response()
    _set_refresh_cookie(response, "synthetic-test-token", settings, max_age=60)
    cookie = response.headers["set-cookie"].lower()
    assert all(token in cookie for token in ("secure", "httponly", "samesite=lax"))
    client = TestClient(create_app(settings))
    headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "idempotency-key"}
    assert (
        client.options(f"{BASE}/executions", headers={**headers, "Origin": settings.public_origin}).status_code == 200
    )
    assert (
        client.options(f"{BASE}/executions", headers={**headers, "Origin": "http://127.0.0.1:5174"}).status_code == 400
    )
    assert client.get("/internal/metrics").status_code == 404

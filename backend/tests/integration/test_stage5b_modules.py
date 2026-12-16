"""Verification snapshot allowlist and project authorization for version history."""

import uuid

from backend.app.models.user import User, UserRole
from backend.tests.integration.test_stage2_api import login

API = "/api/v1"


def test_public_achievements_are_aggregates_and_private_snapshot_requires_auth(stage2_client):
    response = stage2_client.get(f"{API}/showcase/achievements")
    assert response.status_code == 200
    assert response.json() == {
        "verified_on": "2026-12-16",
        "runs": [{"engine": "API", "passed": 38}, {"engine": "Browser", "passed": 22}],
        "source_records": 541909,
        "rules": 25,
    }
    assert stage2_client.get(f"{API}/showcase/data-quality").status_code == 401
    assert stage2_client.get(f"{API}/showcase/demo").status_code == 401


def test_demo_only_receives_published_evidence_and_cannot_read_private_case_versions(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    demo = stage2_client.post(
        f"{API}/projects", headers=headers, json={"name": "Stage 5B demo authorization", "is_demo_visible": True}
    ).json()
    private = stage2_client.post(
        f"{API}/projects", headers=headers, json={"name": "Stage 5B private authorization"}
    ).json()
    case = stage2_client.post(
        f"{API}/test-cases",
        headers=headers,
        json={
            "title": "Private initial title",
            "project_id": private["id"],
            "steps": [{"action": "Review checklist"}],
            "test_type": "POSITIVE",
            "expected_result": "Complete",
        },
    ).json()
    path = f"{API}/test-cases/{case['id']}"
    assert stage2_client.patch(path, headers=headers, json={"title": "Private revised title"}).status_code == 200
    history = stage2_client.get(f"{path}/versions", headers=headers).json()
    assert history["total"] == 1 and history["items"][0]["snapshot"]["title"] == "Private initial title"
    assert "changed_by" not in history["items"][0]
    assert stage2_client.get(f"{path}/versions", headers=headers, params={"offset": 1}).json()["items"] == []

    stage2_client.stage2_settings.demo_enabled = True
    stage2_client.stage2_settings.demo_project_slug = demo["slug"]
    response = stage2_client.post(f"{API}/auth/demo")
    assert response.status_code == 200
    guest = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert stage2_client.get(f"{path}/versions", headers=guest).status_code == 404
    assert stage2_client.patch(path, headers=guest, json={"title": "Forbidden"}).status_code == 404
    assert stage2_client.get(f"{API}/users", headers=guest).status_code == 403
    assert stage2_client.get(f"{API}/showcase/demo", headers=headers).status_code == 404
    showcase = stage2_client.get(f"{API}/showcase/demo", headers=guest).json()
    assert len(showcase["runs"]) == 4
    assert set(showcase["checkout_example"]) == {"expected", "observed", "corrected"}
    assert showcase["checkout_example"] == {"expected": "800.00", "observed": "900.00", "corrected": "800.00"}
    assert all(
        set(run)
        == {
            "engine",
            "checkpoint",
            "recorded_at",
            "passed",
            "failed",
            "skipped",
            "errors",
            "duration_seconds",
        }
        for run in showcase["runs"]
    )
    quality = stage2_client.get(f"{API}/showcase/data-quality", headers=guest).json()
    assert (
        quality["source_records"],
        quality["rules"],
        quality["duplicate_groups"],
        quality["duplicate_rows"],
        quality["missing_customer_ids"],
        quality["product_identifier_anomalies"],
        quality["negative_unit_prices"],
    ) == (
        541909,
        25,
        4881,
        5270,
        135080,
        37,
        2,
    )


def test_admin_can_read_directory_with_inactive_seed_identity(stage2_client):
    with stage2_client.stage2_factory.begin() as db:
        db.add(
            User(
                full_name="Demo Seed",
                email=f"demo-seed-{uuid.uuid4().hex}@qualityops.invalid",
                password_hash="inactive seed fixture",
                role=UserRole.VIEWER,
                is_active=False,
            )
        )
    token = login(stage2_client)
    response = stage2_client.get(f"{API}/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert any(
        row["email"].endswith("@qualityops.invalid") and not row["is_active"] for row in response.json()["items"]
    )


def test_queue_allows_approved_idempotency_header_from_local_frontend_only(stage2_client):
    path = f"{API}/executions"
    headers = {
        "Origin": "http://127.0.0.1:5174",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
    }
    approved = stage2_client.options(path, headers=headers)
    assert approved.status_code == 200
    assert "idempotency-key" in approved.headers["access-control-allow-headers"].lower()
    assert stage2_client.options(path, headers={**headers, "Origin": "https://untrusted.example"}).status_code == 400
    assert (
        stage2_client.options(
            path, headers={**headers, "Access-Control-Request-Headers": "arbitrary-unapproved-header"}
        ).status_code
        == 400
    )

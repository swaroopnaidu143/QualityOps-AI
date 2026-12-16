"""Real HTTP and PostgreSQL checks on the explicitly isolated qualityops_test database."""

import uuid

from sqlalchemy import select

from backend.app.auth.passwords import hash_password
from backend.app.models.test_case import TestCaseVersion as _TestCaseVersion
from backend.app.models.test_run import ResultStatus, RunSource, RunStatus, TestResult, TestRun
from backend.app.models.user import User, UserRole

ORIGIN = {"Origin": "http://localhost:5174"}


def login(client):
    response = client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"email": client.admin_email, "password": client.admin_password}
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_login_sets_httponly_refresh_cookie_and_returns_access_token(stage2_client):
    response = stage2_client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"email": stage2_client.admin_email, "password": stage2_client.admin_password},
    )
    assert response.status_code == 200 and response.json()["access_token"]
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "qualityops_refresh" in cookie


def test_invalid_password_is_generic(stage2_client):
    response = stage2_client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"email": stage2_client.admin_email, "password": "incorrect"}
    )
    assert response.status_code == 401 and response.json()["error"]["message"] == "Invalid email or password"


def test_me_requires_authentication(stage2_client):
    assert stage2_client.get("/api/v1/auth/me").status_code == 401


def test_me_returns_user_without_password_hash(stage2_client):
    token = login(stage2_client)
    response = stage2_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200 and response.json()["role"] == "ADMIN"
    assert "password_hash" not in response.text


def test_project_mutation_requires_authentication(stage2_client):
    assert stage2_client.post("/api/v1/projects", json={"name": "No Access"}).status_code == 401


def test_admin_project_test_case_suite_and_plan_crud(stage2_client):
    token = login(stage2_client)
    auth = {"Authorization": f"Bearer {token}"}
    project_response = stage2_client.post(
        "/api/v1/projects", headers=auth, json={"name": f"Integration {uuid.uuid4()}"}
    )
    assert project_response.status_code == 201, project_response.text
    project = project_response.json()
    project_id = project["id"]
    case_response = stage2_client.post(
        "/api/v1/test-cases",
        headers=auth,
        json={
            "project_id": project_id,
            "title": "Checkout accepts valid card",
            "steps": [{"action": "Submit valid card"}],
            "expected_result": "Order is accepted",
            "test_type": "POSITIVE",
        },
    )
    assert case_response.status_code == 201, case_response.text
    case = case_response.json()
    suite_response = stage2_client.post(
        "/api/v1/test-suites", headers=auth, json={"project_id": project_id, "name": "Checkout suite"}
    )
    assert suite_response.status_code == 201, suite_response.text
    suite = suite_response.json()
    attached = stage2_client.post(
        f"/api/v1/test-suites/{suite['id']}/cases",
        headers=auth,
        json={"test_case_id": case["id"], "execution_order": 0},
    )
    assert attached.status_code == 201
    plan_response = stage2_client.post(
        "/api/v1/test-plans",
        headers=auth,
        json={"project_id": project_id, "name": "Release plan", "start_date": "2026-12-01", "end_date": "2026-12-02"},
    )
    assert plan_response.status_code == 201, plan_response.text
    plan = plan_response.json()
    assert (
        stage2_client.post(
            f"/api/v1/test-plans/{plan['id']}/suites", headers=auth, json={"suite_id": suite["id"]}
        ).status_code
        == 201
    )
    assert stage2_client.get("/api/v1/test-cases", headers=auth, params={"project_id": project_id}).json()["total"] == 1
    assert (
        stage2_client.get("/api/v1/test-suites", headers=auth, params={"project_id": project_id}).json()["total"] == 1
    )
    assert stage2_client.get("/api/v1/test-plans", headers=auth, params={"project_id": project_id}).json()["total"] == 1


def test_demo_endpoint_disabled_by_default(stage2_client):
    assert stage2_client.post("/api/v1/auth/demo").status_code == 404


def test_refresh_rotates_cookie_token(stage2_client):
    stage2_client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"email": stage2_client.admin_email, "password": stage2_client.admin_password},
    )
    first = stage2_client.cookies.get("qualityops_refresh")
    response = stage2_client.post("/api/v1/auth/refresh", headers=ORIGIN)
    assert response.status_code == 200
    second = stage2_client.cookies.get("qualityops_refresh")
    assert first and second and first != second


def test_logout_revokes_session(stage2_client):
    token = login(stage2_client)
    auth = {"Authorization": f"Bearer {token}"}
    assert stage2_client.post("/api/v1/auth/logout", headers={**auth, **ORIGIN}).status_code == 204
    assert stage2_client.get("/api/v1/auth/me", headers=auth).status_code == 401


def test_user_admin_endpoint_is_protected(stage2_client):
    assert stage2_client.get("/api/v1/users").status_code == 401


def test_documentation_available(stage2_client):
    assert stage2_client.get("/docs").status_code == 200
    assert stage2_client.get("/openapi.json").status_code == 200


def test_viewer_is_limited_to_membership_and_cannot_mutate(stage2_client):
    admin = login(stage2_client)
    admin_headers = {"Authorization": f"Bearer {admin}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=admin_headers, json={"name": f"Viewer project {uuid.uuid4()}"}
    ).json()
    private_project = stage2_client.post(
        "/api/v1/projects", headers=admin_headers, json={"name": f"Private project {uuid.uuid4()}"}
    ).json()
    user_response = stage2_client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "full_name": "Restricted Viewer",
            "email": f"viewer-{uuid.uuid4()}@example.com",
            "password": "Viewer-passphrase-42!",
            "role": UserRole.VIEWER.value,
        },
    )
    assert user_response.status_code == 201, user_response.text
    user = user_response.json()
    assert (
        stage2_client.put(f"/api/v1/users/{user['id']}/projects/{project['id']}", headers=admin_headers).status_code
        == 201
    )
    viewer_login = stage2_client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"email": user["email"], "password": "Viewer-passphrase-42!"}
    )
    assert viewer_login.status_code == 200
    viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}
    assert stage2_client.get(f"/api/v1/projects/{project['id']}", headers=viewer_headers).status_code == 200
    assert stage2_client.get(f"/api/v1/projects/{private_project['id']}", headers=viewer_headers).status_code == 404
    assert (
        stage2_client.post(
            "/api/v1/test-cases",
            headers=viewer_headers,
            json={
                "project_id": project["id"],
                "title": "No write",
                "steps": [{"action": "read"}],
                "expected_result": "no",
                "test_type": "NEGATIVE",
            },
        ).status_code
        == 403
    )
    assert stage2_client.get("/api/v1/users", headers=viewer_headers).status_code == 403


def test_demo_session_is_project_scoped_read_only_and_has_no_user_profile(stage2_client):
    admin_token = login(stage2_client)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    demo_response = stage2_client.post(
        "/api/v1/projects",
        headers=admin_headers,
        json={"name": "Sample E-Commerce (Demo)", "slug": "demo-ecommerce", "is_demo_visible": True},
    )
    assert demo_response.status_code == 201, demo_response.text
    demo_id = demo_response.json()["id"]
    private_response = stage2_client.post(
        "/api/v1/projects",
        headers=admin_headers,
        json={"name": "Private", "slug": f"private-{uuid.uuid4()}", "is_demo_visible": False},
    )
    assert private_response.status_code == 201
    stage2_client.stage2_settings.demo_enabled = True
    stage2_client.stage2_settings.demo_project_slug = "demo-ecommerce"
    response = stage2_client.post("/api/v1/auth/demo")
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert stage2_client.get("/api/v1/auth/me", headers=headers).json()["is_demo"] is True
    assert stage2_client.get("/api/v1/projects", headers=headers).json()["total"] == 1
    assert stage2_client.get(f"/api/v1/projects/{demo_id}", headers=headers).status_code == 200
    assert stage2_client.post("/api/v1/projects", headers=headers, json={"name": "No"}).status_code == 403
    assert stage2_client.get("/api/v1/users", headers=headers).status_code == 403
    assert stage2_client.get("/api/v1/audit-logs", headers=headers).status_code == 403


def test_login_requires_trusted_origin(stage2_client):
    response = stage2_client.post(
        "/api/v1/auth/login", json={"email": stage2_client.admin_email, "password": stage2_client.admin_password}
    )
    assert response.status_code == 403


def test_refresh_reuse_revokes_session_family(stage2_client):
    login_response = stage2_client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"email": stage2_client.admin_email, "password": stage2_client.admin_password},
    )
    access = login_response.json()["access_token"]
    old_refresh = stage2_client.cookies.get("qualityops_refresh")
    assert stage2_client.post("/api/v1/auth/refresh", headers=ORIGIN).status_code == 200
    stage2_client.cookies.set("qualityops_refresh", old_refresh, path="/api/v1/auth")
    replay = stage2_client.post("/api/v1/auth/refresh", headers=ORIGIN)
    assert replay.status_code == 401
    assert "max-age=0" in replay.headers.get("set-cookie", "").lower()
    assert stage2_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}).status_code == 401


def test_logout_all_revokes_other_sessions(stage2_client):
    first = login(stage2_client)
    second_response = stage2_client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"email": stage2_client.admin_email, "password": stage2_client.admin_password},
    )
    second = second_response.json()["access_token"]
    assert (
        stage2_client.post(
            "/api/v1/auth/logout-all", headers={"Authorization": f"Bearer {first}", **ORIGIN}
        ).status_code
        == 204
    )
    assert stage2_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {second}"}).status_code == 401


def test_disabled_user_cannot_login(stage2_client):
    email = f"inactive-{uuid.uuid4()}@example.com"
    with stage2_client.stage2_factory() as db:
        db.add(
            User(
                full_name="Inactive User",
                email=email,
                password_hash=hash_password("Inactive-passphrase-42!"),
                role=UserRole.VIEWER,
                is_active=False,
            )
        )
        db.commit()
    response = stage2_client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"email": email, "password": "Inactive-passphrase-42!"}
    )
    assert response.status_code == 401 and response.json()["error"]["message"] == "Invalid email or password"


def test_duplicate_user_email_is_normalized(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    email = f"duplicate-{uuid.uuid4()}@example.com"
    body = {"full_name": "Duplicate User", "email": email, "password": "Unique-passphrase-42!", "role": "VIEWER"}
    assert stage2_client.post("/api/v1/users", headers=headers, json=body).status_code == 201
    body["email"] = email.upper()
    assert stage2_client.post("/api/v1/users", headers=headers, json=body).status_code == 409


def test_last_active_administrator_cannot_be_demoted(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    response = stage2_client.patch(f"/api/v1/users/{stage2_client.admin_id}", headers=headers, json={"role": "VIEWER"})
    assert response.status_code == 409


def test_user_password_hash_is_not_serialized(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    users = stage2_client.get("/api/v1/users", headers=headers)
    assert users.status_code == 200 and "password_hash" not in users.text


def test_test_case_update_creates_historical_snapshot(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Version project {uuid.uuid4()}"}
    ).json()
    case = stage2_client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={
            "project_id": project["id"],
            "title": "Version one",
            "steps": [{"action": "Review"}],
            "expected_result": "Expected one",
            "test_type": "POSITIVE",
        },
    ).json()
    updated = stage2_client.patch(f"/api/v1/test-cases/{case['id']}", headers=headers, json={"title": "Version two"})
    assert updated.status_code == 200 and updated.json()["version"] == 2
    with stage2_client.stage2_factory() as db:
        snapshot = db.scalar(select(_TestCaseVersion).where(_TestCaseVersion.test_case_id == case["id"]))
        assert snapshot.snapshot["title"] == "Version one"


def test_dashboard_empty_metrics_do_not_invent_pass_rate(stage2_client):
    token = login(stage2_client)
    response = stage2_client.get("/api/v1/dashboard/summary", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["actual"]["pass_percentage"] is None


def test_suite_case_order_duplicate_remove_and_archive(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Suite mutations {uuid.uuid4()}"}
    ).json()
    case = stage2_client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={
            "project_id": project["id"],
            "title": "Ordered case",
            "steps": [{"action": "Open page"}],
            "expected_result": "Page opens",
            "test_type": "SMOKE",
        },
    ).json()
    suite = stage2_client.post(
        "/api/v1/test-suites", headers=headers, json={"project_id": project["id"], "name": "Mutable suite"}
    ).json()
    link = f"/api/v1/test-suites/{suite['id']}/cases"
    assert (
        stage2_client.post(link, headers=headers, json={"test_case_id": case["id"], "execution_order": 0}).status_code
        == 201
    )
    assert (
        stage2_client.post(link, headers=headers, json={"test_case_id": case["id"], "execution_order": 1}).status_code
        == 409
    )
    assert (
        stage2_client.patch(f"{link}/{case['id']}/order", headers=headers, json={"execution_order": 4}).status_code
        == 204
    )
    assert stage2_client.delete(f"{link}/{case['id']}", headers=headers).status_code == 204
    assert (
        stage2_client.patch(
            f"/api/v1/test-suites/{suite['id']}", headers=headers, json={"name": "Updated suite"}
        ).status_code
        == 200
    )
    assert stage2_client.delete(f"/api/v1/test-suites/{suite['id']}", headers=headers).status_code == 204


def test_plan_update_date_validation_attach_remove_and_archive(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Plan mutations {uuid.uuid4()}"}
    ).json()
    suite = stage2_client.post(
        "/api/v1/test-suites", headers=headers, json={"project_id": project["id"], "name": "Plan suite"}
    ).json()
    plan = stage2_client.post(
        "/api/v1/test-plans", headers=headers, json={"project_id": project["id"], "name": "Mutable plan"}
    ).json()
    url = f"/api/v1/test-plans/{plan['id']}/suites"
    assert stage2_client.post(url, headers=headers, json={"suite_id": suite["id"], "suite_order": 0}).status_code == 201
    assert stage2_client.post(url, headers=headers, json={"suite_id": suite["id"], "suite_order": 1}).status_code == 409
    assert stage2_client.delete(f"{url}/{suite['id']}", headers=headers).status_code == 204
    invalid = stage2_client.patch(
        f"/api/v1/test-plans/{plan['id']}", headers=headers, json={"start_date": "2026-12-10", "end_date": "2026-12-01"}
    )
    assert invalid.status_code == 422
    assert (
        stage2_client.patch(
            f"/api/v1/test-plans/{plan['id']}", headers=headers, json={"name": "Updated plan"}
        ).status_code
        == 200
    )
    assert stage2_client.delete(f"/api/v1/test-plans/{plan['id']}", headers=headers).status_code == 204


def test_case_search_filters_archive_and_missing_records(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Case filters {uuid.uuid4()}"}
    ).json()
    case = stage2_client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={
            "project_id": project["id"],
            "title": "Boundary amount",
            "steps": [{"action": "Enter limit"}],
            "expected_result": "Limit accepted",
            "test_type": "BOUNDARY",
            "priority": "HIGH",
        },
    ).json()
    result = stage2_client.get(
        "/api/v1/test-cases",
        headers=headers,
        params={
            "project_id": project["id"],
            "search": "Boundary",
            "priority": "HIGH",
            "test_type": "BOUNDARY",
            "sort": "title",
        },
    )
    assert result.status_code == 200 and result.json()["total"] == 1
    assert stage2_client.delete(f"/api/v1/test-cases/{case['id']}", headers=headers).status_code == 204
    assert stage2_client.get(f"/api/v1/test-cases/{case['id']}", headers=headers).status_code == 200
    assert stage2_client.get(f"/api/v1/test-cases/{uuid.uuid4()}", headers=headers).status_code == 404


def test_execution_history_aggregates_real_stored_results(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post("/api/v1/projects", headers=headers, json={"name": f"History {uuid.uuid4()}"}).json()
    case = stage2_client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={
            "project_id": project["id"],
            "title": "Historical case",
            "steps": [{"action": "run"}],
            "expected_result": "pass",
            "test_type": "POSITIVE",
        },
    ).json()
    suite = stage2_client.post(
        "/api/v1/test-suites", headers=headers, json={"project_id": project["id"], "name": "History suite"}
    ).json()
    with stage2_client.stage2_factory() as db:
        run = TestRun(
            project_id=project["id"],
            suite_id=suite["id"],
            triggered_by=uuid.UUID(stage2_client.admin_id),
            status=RunStatus.COMPLETED,
            source=RunSource.EXECUTION,
        )
        db.add(run)
        db.flush()
        run_id = run.id
        db.add_all(
            [
                TestResult(
                    test_run_id=run.id,
                    test_case_id=case["id"],
                    test_case_version=1,
                    test_case_snapshot={"title": "Historical case"},
                    status=ResultStatus.PASSED,
                    expected_result="pass",
                    actual_result="pass",
                    duration_ms=80,
                ),
            ]
        )
        db.commit()
    history = stage2_client.get(f"/api/v1/test-runs/{run_id}", headers=headers)
    assert history.status_code == 200 and history.json()["total_tests"] == 1
    assert history.json()["pass_percentage"] == 100
    results = stage2_client.get(f"/api/v1/test-runs/{run_id}/results", headers=headers)
    assert results.status_code == 200 and results.json()["total"] == 1
    assert results.json()["is_synthetic"] is False
    assert (
        stage2_client.get(
            "/api/v1/test-runs",
            headers=headers,
            params={"project_id": project["id"], "suite_id": suite["id"], "status": "COMPLETED"},
        ).json()["total"]
        == 1
    )
    dashboard = stage2_client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert dashboard["actual"]["total_tests"] == 1 and dashboard["synthetic_demo"]["total_tests"] == 0
    assert stage2_client.post("/api/v1/test-runs", headers=headers, json={}).status_code in (404, 405)


def test_engineer_membership_and_revocation_invalidate_sessions(stage2_client):
    admin_token = login(stage2_client)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=admin_headers, json={"name": f"Engineer access {uuid.uuid4()}"}
    ).json()
    email = f"engineer-{uuid.uuid4()}@example.com"
    created = stage2_client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "full_name": "Project Engineer",
            "email": email,
            "password": "Engineer-passphrase-42!",
            "role": "ENGINEER",
        },
    )
    assert created.status_code == 201
    user_id = created.json()["id"]
    assert (
        stage2_client.put(f"/api/v1/users/{user_id}/projects/{project['id']}", headers=admin_headers).status_code == 201
    )
    engineer_login = stage2_client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"email": email, "password": "Engineer-passphrase-42!"}
    )
    assert engineer_login.status_code == 200
    engineer_headers = {"Authorization": f"Bearer {engineer_login.json()['access_token']}"}
    case = stage2_client.post(
        "/api/v1/test-cases",
        headers=engineer_headers,
        json={
            "project_id": project["id"],
            "title": "Engineer may add",
            "steps": [{"action": "review"}],
            "expected_result": "valid",
            "test_type": "POSITIVE",
        },
    )
    assert case.status_code == 201
    assert (
        stage2_client.delete(f"/api/v1/users/{user_id}/projects/{project['id']}", headers=admin_headers).status_code
        == 204
    )
    assert stage2_client.get("/api/v1/auth/me", headers=engineer_headers).status_code == 401


def test_admin_audit_log_filters_and_response_sanitizes_secrets(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    response = stage2_client.get(
        "/api/v1/audit-logs", headers=headers, params={"action": "auth.login", "limit": 10, "offset": 0}
    )
    assert response.status_code == 200 and response.json()["total"] >= 1
    assert "password_hash" not in response.text and "refresh_token" not in response.text


def test_test_case_schema_rejects_empty_steps_and_unknown_priority(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Validation {uuid.uuid4()}"}
    ).json()
    base = {"project_id": project["id"], "title": "Invalid candidate", "expected_result": "x", "test_type": "POSITIVE"}
    assert stage2_client.post("/api/v1/test-cases", headers=headers, json={**base, "steps": []}).status_code == 422
    assert (
        stage2_client.post(
            "/api/v1/test-cases", headers=headers, json={**base, "steps": [{"action": "Review"}], "priority": "URGENT"}
        ).status_code
        == 422
    )


def test_cross_project_suite_case_association_is_hidden(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project_one = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Association one {uuid.uuid4()}"}
    ).json()
    project_two = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Association two {uuid.uuid4()}"}
    ).json()
    case = stage2_client.post(
        "/api/v1/test-cases",
        headers=headers,
        json={
            "project_id": project_one["id"],
            "title": "Isolated case",
            "steps": [{"action": "review"}],
            "expected_result": "valid",
            "test_type": "POSITIVE",
        },
    ).json()
    suite = stage2_client.post(
        "/api/v1/test-suites", headers=headers, json={"project_id": project_two["id"], "name": "Other project suite"}
    ).json()
    assert (
        stage2_client.post(
            f"/api/v1/test-suites/{suite['id']}/cases",
            headers=headers,
            json={"test_case_id": case["id"], "execution_order": 0},
        ).status_code
        == 404
    )


def test_duplicate_project_membership_returns_conflict(stage2_client):
    token = login(stage2_client)
    headers = {"Authorization": f"Bearer {token}"}
    project = stage2_client.post(
        "/api/v1/projects", headers=headers, json={"name": f"Membership {uuid.uuid4()}"}
    ).json()
    user = stage2_client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "full_name": "Assigned viewer",
            "email": f"member-{uuid.uuid4()}@example.com",
            "password": "Membership-passphrase-42!",
            "role": "VIEWER",
        },
    ).json()
    path = f"/api/v1/users/{user['id']}/projects/{project['id']}"
    assert stage2_client.put(path, headers=headers).status_code == 201
    assert stage2_client.put(path, headers=headers).status_code == 409

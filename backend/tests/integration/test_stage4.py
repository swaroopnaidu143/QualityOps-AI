"""Stage 4 API and database transitions on the isolated PostgreSQL test database."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError

from backend.app.api.routes.defects import TRANSITIONS
from backend.app.auth.passwords import hash_password
from backend.app.models.execution import DefectHistory, ExecutionJob, JobStatus
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.user import User, UserRole
from backend.app.services.executions import claim_job, now, persist_results, recover

BASE = "/api/v1"


def authenticate(client, email, password):
    response = client.post(
        f"{BASE}/auth/login", json={"email": email, "password": password}, headers={"Origin": "http://localhost:5174"}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def context(stage2_client):
    client = stage2_client
    auth = authenticate(client, client.admin_email, client.admin_password)
    project = client.post(f"{BASE}/projects", headers=auth, json={"name": f"Stage 4 {uuid.uuid4()}"}).json()
    suite = client.post(
        f"{BASE}/test-suites", headers=auth, json={"project_id": project["id"], "name": "Controlled regression"}
    ).json()
    payload = {"project_id": project["id"], "suite_id": suite["id"], "runner": "API"}
    return client, auth, payload


def submit(client, auth, data, key=None):
    return client.post(f"{BASE}/executions", headers={**auth, "Idempotency-Key": key or uuid.uuid4().hex}, json=data)


def role_auth(client, project_id, role, member):
    password = "Isolated-suite-passphrase!"
    with client.stage2_factory.begin() as db:
        user = User(
            full_name="Stage 4 isolated permission fixture",
            email=f"{uuid.uuid4()}@example.com",
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.flush()
        if member:
            db.add(ProjectMembership(project_id=uuid.UUID(project_id), user_id=user.id))
    return authenticate(client, user.email, password)


@pytest.mark.parametrize(
    ("role", "member", "expected"),
    [
        (UserRole.ENGINEER, True, 202),
        (UserRole.ENGINEER, False, 404),
        (UserRole.VIEWER, True, 403),
        (UserRole.VIEWER, False, 403),
    ],
)
def test_submit_permissions(context, role, member, expected):
    client, _, data = context
    assert submit(client, role_auth(client, data["project_id"], role, member), data).status_code == expected


@pytest.mark.parametrize("route", ["/executions", "/defects", "/workers/health", "/defects/summary"])
def test_anonymous_stage4_routes(stage2_client, route):
    assert stage2_client.get(BASE + route).status_code == 401


@pytest.mark.parametrize(
    "payload",
    [
        {"runner": "bash"},
        {"command": "unapproved"},
        {"url": "https://example.com"},
        {"timeout_seconds": 4},
        {"timeout_seconds": 901},
    ],
)
def test_execution_boundary_validation(context, payload):
    client, auth, data = context
    assert submit(client, auth, {**data, **payload}).status_code == 422


def test_idempotency_and_active_duplicate(context):
    client, auth, data = context
    first = submit(client, auth, data, "stable-request")
    same = submit(client, auth, data, "stable-request")
    assert first.status_code == same.status_code == 202
    assert first.json()["id"] == same.json()["id"]
    assert submit(client, auth, {**data, "runner": "DATABASE"}, "stable-request").status_code == 409
    assert submit(client, auth, data).status_code == 409


def test_cancel_and_explicit_retry(context):
    client, auth, data = context
    job_id = submit(client, auth, data).json()["id"]
    path = f"{BASE}/executions/{job_id}"
    assert client.post(f"{path}/retry", headers={**auth, "Idempotency-Key": "stage4-retry"}).status_code == 409
    assert client.post(f"{path}/cancel", headers=auth).json()["status"] == "CANCELLED"
    response = client.post(f"{path}/retry", headers={**auth, "Idempotency-Key": "stage4-retry"})
    assert response.status_code == 202 and response.json()["retry_of"] == job_id


@pytest.mark.parametrize("route", ["", "/results", "/artifacts", "/artifacts/{artifact}"])
def test_execution_evidence_is_project_scoped(context, route):
    client, auth, data = context
    job_id = submit(client, auth, data).json()["id"]
    unrelated = role_auth(client, data["project_id"], UserRole.ENGINEER, False)
    assert (
        client.get(f"{BASE}/executions/{job_id}{route.format(artifact=uuid.uuid4())}", headers=unrelated).status_code
        == 404
    )
    assert client.get(f"{BASE}/executions", headers=unrelated).json()["total"] == 0


def test_demo_is_denied_even_for_visible_project(context):
    client, auth, data = context
    client.stage2_settings.demo_enabled = True
    project = client.get(f"{BASE}/projects/{data['project_id']}", headers=auth).json()
    client.stage2_settings.demo_project_slug = project["slug"]
    assert (
        client.patch(f"{BASE}/projects/{data['project_id']}", headers=auth, json={"is_demo_visible": True}).status_code
        == 200
    )
    response = client.post(f"{BASE}/auth/demo")
    assert response.status_code == 200
    guest = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert submit(client, guest, data).status_code == 403
    assert client.get(f"{BASE}/executions", headers=guest).json()["total"] == 0
    assert client.get(f"{BASE}/defects", headers=guest).json()["total"] == 0


def test_demo_runner_is_operator_opt_in(context):
    client, auth, data = context
    assert submit(client, auth, {**data, "runner": "CHECKOUT_DEFECT"}).status_code == 403


def test_claim_fenced_and_recovery_bounded(context):
    client, auth, data = context
    job_id = uuid.UUID(submit(client, auth, data).json()["id"])
    with client.stage2_factory.begin() as db:
        job = claim_job(db, job_id)
        token = job.claim
    with client.stage2_factory.begin() as db:
        assert claim_job(db, job_id) is None
        job = db.get(ExecutionJob, job_id)
        assert job.claim == token
        job.lease_until = now() - timedelta(seconds=1)
        recover(db, job, "WORKER_LEASE_EXPIRED")
    with client.stage2_factory.begin() as db:
        job = claim_job(db, job_id)
        assert job.claim != token and job.attempts == 2
        job.attempts = 3
        recover(db, job, "DEPENDENCY_UNAVAILABLE")
        assert job.status == JobStatus.ERROR


def test_running_cancel_flag_prevents_retry(context):
    client, auth, data = context
    job_id = uuid.UUID(submit(client, auth, data).json()["id"])
    with client.stage2_factory.begin() as db:
        claim_job(db, job_id)
    assert client.post(f"{BASE}/executions/{job_id}/cancel", headers=auth).json()["cancel_requested"]
    with client.stage2_factory.begin() as db:
        job = db.get(ExecutionJob, job_id)
        recover(db, job, "WORKER_LEASE_EXPIRED")
        assert job.status == JobStatus.CANCELLED


def test_assertions_create_one_defect_and_preserve_evidence(context, tmp_path, monkeypatch):
    from backend.app.api.routes import executions
    from backend.app.services import executions as service

    client, auth, data = context
    monkeypatch.setattr(service, "ARTIFACT_ROOT", tmp_path)
    monkeypatch.setattr(executions, "ARTIFACT_ROOT", tmp_path)
    rows = [{"scenario": "coupon", "status": "FAILED", "category": "ASSERTION", "expected": "800", "actual": "900"}]
    defects = f"{BASE}/defects"
    for occurrence in (1, 2):
        job_id = uuid.UUID(submit(client, auth, data).json()["id"])
        with client.stage2_factory.begin() as db:
            persist_results(db, claim_job(db, job_id), rows)
        listing = client.get(defects, headers=auth).json()
        assert listing["total"] == 1
        defect = listing["items"][0]
        assert defect["occurrence_count"] == occurrence
        path = f"{defects}/{defect['id']}"
        assert client.patch(path, headers=auth, json={"status": "RESOLVED"}).status_code == 200
        if occurrence == 1:
            assert client.patch(path, headers=auth, json={"status": "CLOSED"}).status_code == 200
    assert len(client.get(f"{path}/history", headers=auth).json()["items"]) == 5
    artifact = client.get(f"{BASE}/executions/{job_id}/artifacts", headers=auth).json()["items"][0]
    assert client.get(artifact["url"], headers=auth).json() == rows
    with client.stage2_factory() as db, pytest.raises(DBAPIError, match="append-only"):
        db.execute(delete(DefectHistory).where(DefectHistory.id == select(DefectHistory.id).limit(1).scalar_subquery()))


@pytest.mark.parametrize(
    ("status", "allowed"),
    [
        ("OPEN", "INVESTIGATING"),
        ("INVESTIGATING", "RESOLVED"),
        ("RESOLVED", "CLOSED"),
        ("CLOSED", "REOPENED"),
        ("REOPENED", "RESOLVED"),
    ],
)
def test_defect_state_graph(status, allowed):
    assert allowed in TRANSITIONS[status] and status not in TRANSITIONS[status]


def test_manual_defect_validation_and_assignments(context):
    client, auth, data = context
    path = f"{BASE}/defects"
    payload = {"project_id": data["project_id"], "title": "Invalid amount", "description": "Observed and verified."}
    assert client.post(path, headers=auth, json={**payload, "severity": "invalid"}).status_code == 422
    created = client.post(path, headers=auth, json=payload)
    assert created.status_code == 201
    assert client.post(path, headers=auth, json=payload).status_code == 409
    item = f"{path}/{created.json()['id']}"
    assert client.patch(item, headers=auth, json={"status": "CLOSED"}).status_code == 409
    assert client.patch(item, headers=auth, json={"assigned_user_id": str(uuid.uuid4())}).status_code == 422
    assert client.patch(item, headers=auth, json={"assigned_user_id": client.admin_id}).status_code == 200
    assert client.get(path, headers=auth, params={"search": "Invalid"}).json()["total"] == 1

"""Run a localhost authenticated Stage 4 demonstration against live Docker workers."""

import argparse
import logging
import os
import secrets
import socket
import threading
import time
import uuid
from datetime import timedelta

import httpx
import uvicorn
from backend.app.auth.passwords import hash_password
from backend.app.db.session import SessionLocal
from backend.app.models.execution import JobStatus
from backend.app.models.project import Project
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.test_suite import SuiteStatus, TestSuite
from backend.app.models.user import User, UserRole
from backend.app.services.executions import claim_job, now


def require(response, status):
    if response.status_code != status:
        message = response.json().get("error", {}).get("message", "Unexpected response")
        raise RuntimeError(
            f"{response.request.method} {response.request.url.path}: HTTP {response.status_code}: {message}"
        )
    return response.json() if response.content else None


def wait_for(client, job_id, state, seconds=300):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        job = require(client.get(f"/executions/{job_id}"), 200)
        if job["status"] not in {"QUEUED", "RUNNING"}:
            if job["status"] != state:
                raise RuntimeError(f"{job['runner']} ended {job['status']}; expected {state}; {job['diagnostic']}")
            print(f"{job['runner']} {state}, attempts={job['attempts']}, duration_ms={job['duration_ms']}", flush=True)
            return job
        time.sleep(1)
    raise RuntimeError("Worker did not finish before the demonstration deadline")


def run_engines(client, data):
    for runner, expected, count in (("API", "PASSED", 38), ("DATABASE", "FAILED", 25), ("BROWSER", "PASSED", 22)):
        job = require(
            client.post("/executions", headers={"Idempotency-Key": uuid.uuid4().hex}, json={**data, "runner": runner}),
            202,
        )
        wait_for(client, job["id"], expected)
        results = require(client.get(f"/executions/{job['id']}/results"), 200)["items"]
        assert len(results) == count
        print(f"{runner}: {count} persisted results", flush=True)


def run_recovery(client, data):
    payload = {**data, "runner": "CHECKOUT_FIXED"}
    for cancel in (True, False):
        queued = require(client.post("/executions", headers={"Idempotency-Key": uuid.uuid4().hex}, json=payload), 202)
        job_id = queued["id"]
        # Model a worker that disappeared after claiming, without stopping another user's worker.
        with SessionLocal.begin() as db:
            job = claim_job(db, uuid.UUID(job_id))
            if job is None:
                raise RuntimeError("Dispatcher claimed the recovery fixture before it could be isolated")
            job.lease_until = now() + timedelta(seconds=10)
        if cancel:
            require(client.post(f"/executions/{job_id}/cancel"), 202)
        with SessionLocal.begin() as db:
            from backend.app.models.execution import ExecutionJob

            job = db.get(ExecutionJob, uuid.UUID(job_id))
            if job.status == JobStatus.RUNNING:
                job.lease_until = now() - timedelta(seconds=1)
        completed = wait_for(client, job_id, "CANCELLED" if cancel else "PASSED")
        assert completed["attempts"] == (1 if cancel else 2)
    print("Live dispatcher recovered injected expired leases and honored cancellation", flush=True)


def run_workflow(client, project_id, suite_id, full, engines_only):
    data = {"project_id": str(project_id), "suite_id": str(suite_id), "runner": "CHECKOUT_DEFECT"}
    if engines_only:
        run_engines(client, data)
        run_recovery(client, data)
        return
    key = {"Idempotency-Key": uuid.uuid4().hex}
    initial = require(client.post("/executions", headers=key, json=data), 202)
    job_id = initial["id"]
    assert require(client.post("/executions", headers=key, json=data), 202)["id"] == job_id
    wait_for(client, job_id, "FAILED")
    result = require(client.get(f"/executions/{job_id}/results"), 200)["items"][0]
    assert result["expected_result"] == "800.00" and result["actual_result"] == "900.00"
    evidence = require(client.get(f"/executions/{job_id}/artifacts"), 200)["items"][0]
    assert require(client.get(evidence["url"].removeprefix("/api/v1")), 200)[0]["actual"] == "900.00"
    repeat = require(client.post(f"/executions/{job_id}/retry", headers={"Idempotency-Key": uuid.uuid4().hex}), 202)
    wait_for(client, repeat["id"], "FAILED")
    defects = require(client.get("/defects", params={"project_id": str(project_id)}), 200)
    assert defects["total"] == 1
    defect = defects["items"][0]
    assert defect["occurrence_count"] == 2 and defect["evidence_refs"]
    path = f"/defects/{defect['id']}"
    assert len(require(client.get(f"{path}/history"), 200)["items"]) == 2
    fixed = require(
        client.post(
            "/executions", headers={"Idempotency-Key": uuid.uuid4().hex}, json={**data, "runner": "CHECKOUT_FIXED"}
        ),
        202,
    )
    wait_for(client, fixed["id"], "PASSED")
    for status in ("INVESTIGATING", "RESOLVED", "CLOSED"):
        assert require(client.patch(path, json={"status": status}), 200)["status"] == status
    print("One defect, two occurrences, downloadable evidence and a passing corrected run", flush=True)
    if full:
        run_engines(client, data)
        run_recovery(client, data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--engines-only", action="store_true")
    args = parser.parse_args()
    os.environ["QUALITYOPS_CONTROLLED_DEMO"] = "1"
    suffix = uuid.uuid4().hex[:12]
    email = f"workflow-{suffix}@example.com"
    password = secrets.token_urlsafe(32)
    with SessionLocal.begin() as db:
        engineer = User(
            email=email,
            full_name="Stage 4 temporary engineer",
            role=UserRole.ENGINEER,
            is_active=True,
            password_hash=hash_password(password),
        )
        project = Project(name=f"Stage 4 checkout demonstration {suffix}", slug=f"stage4-demo-{suffix}")
        db.add_all([engineer, project])
        db.flush()
        suite = TestSuite(
            project_id=project.id,
            name="QualityShop controlled execution",
            created_by=engineer.id,
            status=SuiteStatus.ACTIVE,
        )
        db.add_all([suite, ProjectMembership(project_id=project.id, user_id=engineer.id)])
        db.flush()
        user_id, project_id, suite_id = engineer.id, project.id, suite.id
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config("backend.app.main:app", access_log=False, log_level="critical"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("Local demonstration API did not start")
            logging.getLogger("httpx").setLevel(logging.WARNING)
            logging.getLogger("qualityops.requests").setLevel(logging.WARNING)
            with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=10, trust_env=False) as client:
                login = require(
                    client.post(
                        "/auth/login",
                        headers={"Origin": "http://localhost:5174"},
                        json={"email": email, "password": password},
                    ),
                    200,
                )
                client.headers["Authorization"] = f"Bearer {login['access_token']}"
                deadline = time.monotonic() + 30
                expected_workers = 2 if args.full or args.engines_only else 1
                while require(client.get("/workers/health"), 200)["active_workers"] < expected_workers:
                    if time.monotonic() > deadline:
                        raise RuntimeError("No fresh worker heartbeat")
                    time.sleep(1)
                run_workflow(client, project_id, suite_id, args.full, args.engines_only)
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            with SessionLocal.begin() as db:
                db.get(User, user_id).is_active = False


if __name__ == "__main__":
    main()

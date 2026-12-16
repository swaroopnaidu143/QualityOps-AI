"""Verify the worker's database boundaries with controlled runner responses."""

import json
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.app.models.execution import ExecutionJob, WorkerHeartbeat
from backend.app.models.project import Project
from backend.app.models.test_run import RunStatus, TestRun
from backend.app.models.test_suite import TestSuite
from backend.app.services import executions
from backend.app.workers import tasks


@pytest.fixture
def worker_job(stage2_client, monkeypatch, tmp_path):
    factory = stage2_client.stage2_factory
    user_id = uuid.UUID(stage2_client.admin_id)
    monkeypatch.setattr(tasks, "SessionLocal", factory)
    monkeypatch.setattr(tasks, "ARTIFACT_ROOT", tmp_path)
    monkeypatch.setattr(executions, "ARTIFACT_ROOT", tmp_path)
    with factory.begin() as db:
        project = Project(name="Worker database fixture", slug=f"worker-{uuid.uuid4().hex}")
        db.add(project)
        db.flush()
        suite = TestSuite(project_id=project.id, created_by=user_id, name="Worker state tests")
        db.add(suite)
        db.flush()
        run = TestRun(project_id=project.id, suite_id=suite.id, status=RunStatus.QUEUED)
        db.add(run)
        db.flush()
        db.add(
            ExecutionJob(
                id=run.id,
                project_id=project.id,
                requested_by=user_id,
                runner="API",
                request_key=uuid.uuid4().hex,
                timeout_seconds=5,
                status="QUEUED",
            )
        )
    return factory, run.id


@pytest.mark.parametrize(
    ("outcome", "final"),
    [
        ("RESULTS", "PASSED"),
        ("TRANSIENT", "QUEUED"),
        ("TIMED_OUT", "TIMED_OUT"),
        ("ERROR", "ERROR"),
    ],
)
def test_worker_commits_terminal_state_or_backoff_once(worker_job, monkeypatch, outcome, final):
    factory, job_id = worker_job
    calls = []

    def simulate(claimed_id, claim, name, timeout, output):
        assert claimed_id == job_id and name == "API" and timeout == 5
        assert tasks.renew(job_id, uuid.uuid4()) == "LOST"
        assert tasks.renew(job_id, claim) == "RUNNING"
        calls.append(claim)
        if outcome == "RESULTS":
            output.write_text(
                json.dumps([{"scenario": "controlled", "status": "PASSED", "expected": "ok", "actual": "ok"}]),
                encoding="utf-8",
            )
        return outcome

    monkeypatch.setattr(tasks, "supervise", simulate)
    tasks.run_execution.run(str(job_id), 0)
    tasks.run_execution.run(str(job_id), 0)
    with factory() as db:
        job = db.get(ExecutionJob, job_id)
        assert job.status == final and job.attempts == len(calls) == 1
        assert job.claim is None


def test_worker_heartbeat_upsert(worker_job):
    factory, _ = worker_job
    name = uuid.uuid4().hex
    sender = SimpleNamespace(eventer=SimpleNamespace(hostname=name))
    tasks.heartbeat(sender)
    with factory() as db:
        first = db.get(WorkerHeartbeat, name).seen_at
    tasks.heartbeat(sender)
    with factory() as db:
        row = db.get(WorkerHeartbeat, name)
        assert row.queue == tasks.WORKER_QUEUE
        assert row.seen_at >= first


def test_cancelled_worker_discards_results(worker_job, monkeypatch):
    factory, job_id = worker_job

    def cancel(claimed_id, claim, *args):
        with factory.begin() as db:
            db.get(ExecutionJob, claimed_id).cancel_requested = True
        assert tasks.renew(claimed_id, claim) == "CANCELLED"
        return "CANCELLED"

    monkeypatch.setattr(tasks, "supervise", Mock(side_effect=cancel))
    tasks.run_execution.run(str(job_id), 0)
    with factory() as db:
        assert db.get(ExecutionJob, job_id).status == "CANCELLED"

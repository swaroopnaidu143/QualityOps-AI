"""Claim and supervise one predefined test runner in a Linux child process."""

import json
import logging
import os
import signal
import subprocess
import sys
import time
import uuid
from datetime import timedelta
from pathlib import Path

from celery.signals import heartbeat_sent, worker_process_init
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from backend.app.db.session import SessionLocal, engine
from backend.app.models.execution import JobStatus, WorkerHeartbeat
from backend.app.services.executions import (
    ARTIFACT_ROOT,
    LEASE_SECONDS,
    claim_job,
    finish,
    lock_job,
    now,
    persist_results,
    recover,
)
from backend.app.workers.celery_app import TASK_NAME, WORKER_QUEUE, app, queue_for

logger = logging.getLogger(__name__)


@worker_process_init.connect
def reset_database_pool(**kwargs):
    engine.dispose(close=False)


@heartbeat_sent.connect
def heartbeat(sender, **kwargs):
    try:
        with SessionLocal.begin() as db:
            identity = sender.eventer.hostname
            statement = insert(WorkerHeartbeat).values(id=identity, queue=WORKER_QUEUE, seen_at=now())
            db.execute(
                statement.on_conflict_do_update(
                    index_elements=[WorkerHeartbeat.id],
                    set_={"seen_at": statement.excluded.seen_at},
                )
            )
    except SQLAlchemyError:
        logger.warning("Worker heartbeat could not reach PostgreSQL")


def renew(job_id, claim):
    with SessionLocal.begin() as db:
        job = lock_job(db, job_id)
        if not job or job.claim != claim:
            return "LOST"
        if job.cancel_requested:
            return "CANCELLED"
        job.lease_until = now() + timedelta(seconds=LEASE_SECONDS)
        return "RUNNING"


def stop_process(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
    except ProcessLookupError:
        process.wait()


def supervise(job_id, claim, runner, timeout, output):
    process = subprocess.Popen(
        [sys.executable, "-m", "backend.app.workers.runner", runner, str(output)],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={**os.environ, "QUALITYOPS_CASE_EVIDENCE": str(output.parent)},
    )
    deadline = time.monotonic() + timeout
    try:
        while process.poll() is None:
            if time.monotonic() >= deadline:
                return "TIMED_OUT"
            state = renew(job_id, claim)
            if state != "RUNNING":
                return state
            time.sleep(1)
        if process.returncode == 75:
            return "TRANSIENT"
        return "RESULTS" if process.returncode == 0 else "ERROR"
    finally:
        if process.poll() is None:
            stop_process(process)


@app.task(name=TASK_NAME)
def run_execution(raw_job_id, expected_attempts):
    job_id = uuid.UUID(raw_job_id)
    with SessionLocal.begin() as db:
        job = lock_job(db, job_id)
        if not job or job.attempts != expected_attempts or queue_for(job.runner) != WORKER_QUEUE:
            return
        job = claim_job(db, job_id)
        if not job:
            return
        claim, runner, timeout = job.claim, job.runner, job.timeout_seconds
    folder = ARTIFACT_ROOT / str(job_id) / str(claim)
    output = folder / "results.tmp"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        state = supervise(job_id, claim, runner, timeout, output)
        rows = json.loads(output.read_text(encoding="utf-8")) if state == "RESULTS" else []
    except (OSError, ValueError, SQLAlchemyError):
        state, rows = "ERROR", []
    finally:
        Path(output).unlink(missing_ok=True)
    with SessionLocal.begin() as db:
        job = lock_job(db, job_id)
        if not job or job.claim != claim:
            return
        if job.cancel_requested:
            finish(db, job, JobStatus.CANCELLED)
        elif state == "RESULTS":
            persist_results(db, job, rows)
        elif state == "TRANSIENT":
            recover(db, job, "DEPENDENCY_UNAVAILABLE")
        elif state == "TIMED_OUT":
            finish(db, job, JobStatus.TIMED_OUT, "DEADLINE_EXCEEDED")
        else:
            finish(db, job, JobStatus.ERROR, "RUNNER_ERROR")

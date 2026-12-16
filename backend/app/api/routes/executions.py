"""Authenticated access to controlled asynchronous executions and their evidence."""

import hashlib
import os
import uuid
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.session import get_db
from backend.app.models.execution import ExecutionJob, JobStatus, Runner, WorkerHeartbeat
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.test_artifact import TestArtifact
from backend.app.models.test_case import TestCase
from backend.app.models.test_run import RunStatus, TestResult, TestRun
from backend.app.models.test_suite import SuiteStatus, TestSuite
from backend.app.models.user import UserRole
from backend.app.security.dependencies import allowed_project_ids, ensure_project_access, get_current_principal
from backend.app.security.principal import Principal
from backend.app.services.executions import ACTIVE, ARTIFACT_ROOT, DEMO_RUNNERS, finish, now

router = APIRouter(tags=["executions"])
Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[Principal, Depends(get_current_principal)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128, pattern=r"^[a-zA-Z0-9_.:-]+$")]


class ExecutionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: uuid.UUID
    suite_id: uuid.UUID
    runner: Runner
    test_case_id: uuid.UUID | None = None
    timeout_seconds: int = Field(240, ge=5, le=900)


def project_scope(db, actor, column):
    if actor.is_demo:
        return column.in_([])
    allowed = allowed_project_ids(db, actor)
    active = select(Project.id).where(Project.status == ProjectStatus.ACTIVE)
    return column.in_(active if allowed is None else active.where(Project.id.in_(allowed)))


def get_job(db, actor, job_id, *, write=False):
    if actor.is_demo:
        raise HTTPException(404, "Execution not found")
    statement = select(ExecutionJob).where(ExecutionJob.id == job_id)
    job = db.scalar(statement.with_for_update() if write else statement)
    if not job:
        raise HTTPException(404, "Execution not found")
    ensure_project_access(db, actor, job.project_id, write=write)
    return job


def serialize_job(job, run):
    return {
        "id": job.id,
        "project_id": job.project_id,
        "requested_by": job.requested_by,
        "suite_id": run.suite_id,
        "runner": job.runner,
        "status": job.status,
        "attempts": job.attempts,
        "timeout_seconds": job.timeout_seconds,
        "cancel_requested": job.cancel_requested,
        "created_at": job.created_at,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "duration_ms": run.duration_ms,
        "diagnostic": job.diagnostic,
        "retry_of": job.retry_of,
        "test_case_id": job.test_case_id,
        "controlled_demo": job.runner in DEMO_RUNNERS,
    }


def enqueue(db, actor, data, key, retry_of=None):
    if not get_settings().worker_execution_enabled:
        raise HTTPException(503, "Execution is disabled on this deployment")
    ensure_project_access(db, actor, data.project_id, write=True)
    if data.runner in DEMO_RUNNERS and os.environ.get("QUALITYOPS_CONTROLLED_DEMO") != "1":
        raise HTTPException(403, "Controlled checkout demonstration is disabled")
    # Serialize submissions within a project so idempotency and active-work checks are atomic.
    db.execute(select(Project.id).where(Project.id == data.project_id).with_for_update())
    existing = db.scalar(
        select(ExecutionJob).where(
            ExecutionJob.project_id == data.project_id,
            ExecutionJob.requested_by == actor.user_id,
            ExecutionJob.request_key == key,
        )
    )
    if existing:
        run = db.get(TestRun, existing.id)
        if (run.suite_id, existing.runner, existing.timeout_seconds, existing.test_case_id, existing.retry_of) != (
            data.suite_id,
            data.runner,
            data.timeout_seconds,
            data.test_case_id,
            retry_of,
        ):
            raise HTTPException(409, "Idempotency key already used for a different request")
        return serialize_job(existing, run)
    suite = db.get(TestSuite, data.suite_id)
    if not suite or suite.project_id != data.project_id or suite.status == SuiteStatus.ARCHIVED:
        raise HTTPException(404, "Suite not found")
    if data.test_case_id:
        case = db.get(TestCase, data.test_case_id)
        if not case or case.project_id != data.project_id:
            raise HTTPException(404, "Test case not found")
        if data.runner not in DEMO_RUNNERS:
            raise HTTPException(422, "A test case reference is supported for single-scenario runners")
    active = db.scalar(
        select(ExecutionJob.id)
        .join(TestRun, TestRun.id == ExecutionJob.id)
        .where(
            ExecutionJob.project_id == data.project_id,
            TestRun.suite_id == data.suite_id,
            ExecutionJob.runner == data.runner,
            ExecutionJob.status.in_(ACTIVE),
        )
        .limit(1)
    )
    if active:
        raise HTTPException(409, "This suite and runner already have an active execution")
    run = TestRun(
        project_id=data.project_id,
        suite_id=data.suite_id,
        status=RunStatus.QUEUED,
        triggered_by=actor.user_id,
        engine_type=data.runner,
        execution_origin="CELERY",
    )
    db.add(run)
    db.flush()
    job = ExecutionJob(
        id=run.id,
        project_id=data.project_id,
        requested_by=actor.user_id,
        runner=data.runner,
        request_key=key,
        status=JobStatus.QUEUED,
        timeout_seconds=data.timeout_seconds,
        retry_of=retry_of,
        test_case_id=data.test_case_id,
    )
    db.add(job)
    db.commit()
    return serialize_job(job, run)


@router.post("/executions", status_code=202)
def create_execution(data: ExecutionCreate, key: Key, db: Db, actor: Actor):
    if actor.role not in (UserRole.ADMIN, UserRole.ENGINEER) or actor.is_demo:
        raise HTTPException(403, "Execution permission required")
    return enqueue(db, actor, data, key)


@router.get("/executions")
def list_executions(
    db: Db,
    actor: Actor,
    project_id: uuid.UUID | None = None,
    status: JobStatus | None = None,
    runner: Runner | None = None,
    order: Literal["newest", "oldest"] = "newest",
    limit: Limit = 50,
    offset: Offset = 0,
):
    conditions = [project_scope(db, actor, ExecutionJob.project_id)]
    for column, value in (
        (ExecutionJob.project_id, project_id),
        (ExecutionJob.status, status),
        (ExecutionJob.runner, runner),
    ):
        if value is not None:
            conditions.append(column == value)
    ordering = ExecutionJob.created_at.desc() if order == "newest" else ExecutionJob.created_at.asc()
    records = db.execute(
        select(ExecutionJob, TestRun)
        .join(TestRun, TestRun.id == ExecutionJob.id)
        .where(*conditions)
        .order_by(ordering, ExecutionJob.id)
        .offset(offset)
        .limit(limit)
    )
    return {
        "items": [serialize_job(job, run) for job, run in records],
        "total": db.scalar(select(func.count()).select_from(ExecutionJob).where(*conditions)),
    }


@router.get("/executions/{job_id}")
def read_execution(job_id: uuid.UUID, db: Db, actor: Actor):
    return serialize_job(get_job(db, actor, job_id), db.get(TestRun, job_id))


@router.post("/executions/{job_id}/cancel", status_code=202)
def cancel_execution(job_id: uuid.UUID, db: Db, actor: Actor):
    job = get_job(db, actor, job_id, write=True)
    if job.status not in (*ACTIVE, JobStatus.CANCELLED):
        raise HTTPException(409, "Execution already finished")
    job.cancel_requested = True
    if job.status == JobStatus.QUEUED:
        finish(db, job, JobStatus.CANCELLED)
    db.commit()
    return serialize_job(job, db.get(TestRun, job.id))


@router.post("/executions/{job_id}/retry", status_code=202)
def retry_execution(job_id: uuid.UUID, key: Key, db: Db, actor: Actor):
    job = get_job(db, actor, job_id, write=True)
    if job.status not in (JobStatus.ERROR, JobStatus.TIMED_OUT, JobStatus.CANCELLED, JobStatus.FAILED):
        raise HTTPException(409, "Execution cannot be retried")
    run = db.get(TestRun, job.id)
    return enqueue(
        db,
        actor,
        ExecutionCreate(
            project_id=job.project_id,
            suite_id=run.suite_id,
            runner=job.runner,
            timeout_seconds=job.timeout_seconds,
            test_case_id=job.test_case_id,
        ),
        key,
        retry_of=job.id,
    )


@router.get("/executions/{job_id}/results")
def read_results(job_id: uuid.UUID, db: Db, actor: Actor, limit: Limit = 50, offset: Offset = 0):
    get_job(db, actor, job_id)
    return {
        "items": list(
            db.scalars(
                select(TestResult)
                .where(TestResult.test_run_id == job_id)
                .order_by(TestResult.created_at, TestResult.id)
                .offset(offset)
                .limit(limit)
            )
        )
    }


@router.get("/executions/{job_id}/artifacts")
def read_artifacts(job_id: uuid.UUID, db: Db, actor: Actor, limit: Limit = 50, offset: Offset = 0):
    get_job(db, actor, job_id)
    rows = db.scalars(
        select(TestArtifact)
        .where(TestArtifact.test_run_id == job_id)
        .order_by(TestArtifact.created_at, TestArtifact.id)
        .offset(offset)
        .limit(limit)
    )
    return {
        "items": [
            {
                "id": row.id,
                "kind": row.kind,
                "sha256": row.sha256,
                "size_bytes": row.size_bytes,
                "url": f"/api/v1/executions/{job_id}/artifacts/{row.id}",
            }
            for row in rows
        ]
    }


@router.get("/executions/{job_id}/artifacts/{artifact_id}")
def download_artifact(job_id: uuid.UUID, artifact_id: uuid.UUID, db: Db, actor: Actor):
    get_job(db, actor, job_id)
    row = db.get(TestArtifact, artifact_id)
    if not row or row.test_run_id != job_id:
        raise HTTPException(404, "Artifact not found")
    path = (ARTIFACT_ROOT / row.storage_path).resolve()
    if not path.is_relative_to(ARTIFACT_ROOT / str(job_id)) or not path.is_file() or row.size_bytes > 10_000_000:
        raise HTTPException(404, "Artifact not found")
    content = path.read_bytes()
    if len(content) != row.size_bytes or hashlib.sha256(content).hexdigest() != row.sha256:
        raise HTTPException(404, "Artifact not found")
    return Response(
        content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{artifact_id}{path.suffix}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/workers/health")
def workers_health(db: Db, actor: Actor):
    if actor.is_demo or actor.role not in (UserRole.ADMIN, UserRole.ENGINEER):
        raise HTTPException(403, "Worker health permission required")
    rows = list(
        db.execute(
            select(WorkerHeartbeat.queue, func.count())
            .where(WorkerHeartbeat.seen_at >= now() - timedelta(seconds=15))
            .group_by(WorkerHeartbeat.queue)
        )
    )
    return {"active_workers": sum(count for _, count in rows), "queues": dict(rows)}

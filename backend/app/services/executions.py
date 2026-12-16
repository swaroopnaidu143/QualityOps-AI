"""Database state transitions for durable execution dispatch and completion."""

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from backend.app.models.execution import Defect, DefectHistory, ExecutionJob, JobStatus
from backend.app.models.insights import PerformanceMeasurement
from backend.app.models.test_artifact import TestArtifact
from backend.app.models.test_run import ResultStatus, RunStatus, TestResult, TestRun
from backend.app.schemas.performance import PerformanceStats

LEASE_SECONDS = 30
MAX_ATTEMPTS = 3
ACTIVE = (JobStatus.QUEUED, JobStatus.RUNNING)
DEMO_RUNNERS = {"CHECKOUT_DEFECT", "CHECKOUT_FIXED"}
ARTIFACT_ROOT = Path(os.getenv("QUALITYOPS_EXECUTION_ARTIFACTS", "artifacts/executions")).resolve()


def now():
    return datetime.now(UTC)


def lock_job(db, job_id):
    return db.scalar(select(ExecutionJob).where(ExecutionJob.id == job_id).with_for_update())


def finish(db, job, status, diagnostic=None):
    timestamp = now()
    run = db.get(TestRun, job.id)
    run.status = RunStatus(status)
    job.status = status
    job.diagnostic = diagnostic
    job.claim = job.lease_until = None
    if status == JobStatus.QUEUED:
        job.dispatch_after = timestamp + timedelta(seconds=2**job.attempts)
        return
    run.completed_at = timestamp
    run.duration_ms = max(0, round((timestamp - run.started_at).total_seconds() * 1000)) if run.started_at else 0


def recover(db, job, reason):
    if job.cancel_requested:
        finish(db, job, JobStatus.CANCELLED)
    elif job.attempts < MAX_ATTEMPTS:
        finish(db, job, JobStatus.QUEUED, reason)
    else:
        finish(db, job, JobStatus.ERROR, reason)


def claim_job(db, job_id):
    job = lock_job(db, job_id)
    if not job or job.status != JobStatus.QUEUED:
        return None
    job.status = JobStatus.RUNNING
    job.claim = uuid.uuid4()
    job.attempts += 1
    job.lease_until = now() + timedelta(seconds=LEASE_SECONDS)
    run = db.get(TestRun, job.id)
    run.status = RunStatus.RUNNING
    run.started_at = run.started_at or now()
    return job


def record_failure(db, job, result, evidence_ids):
    scenario = result.test_case_snapshot["scenario"]
    fp = hashlib.sha256(f"{job.runner}:{scenario}:ASSERTION".encode()).hexdigest()
    values = dict(
        project_id=job.project_id,
        execution_id=job.id,
        test_case_id=result.test_case_id,
        title=f"Assertion failed: {scenario}"[:240],
        description="A controlled test assertion failed.",
        expected_result=result.expected_result,
        actual_result=result.actual_result,
        reproduction_steps=[f"Run {job.runner}", f"Observe {scenario}"],
        evidence_refs=evidence_ids,
        severity="HIGH",
        priority="HIGH",
        status="OPEN",
        fingerprint=fp,
        occurrence_count=1,
    )
    statement = insert(Defect).values(**values)
    defect_id = db.scalar(statement.on_conflict_do_nothing(constraint="uq_defect_fingerprint").returning(Defect.id))
    event = "CREATED"
    if defect_id is None:
        defect = db.scalar(
            select(Defect)
            .where(
                Defect.project_id == job.project_id,
                Defect.fingerprint == fp,
            )
            .with_for_update()
        )
        defect_id = defect.id
        defect.occurrence_count += 1
        defect.updated_at = now()
        defect.execution_id = job.id
        defect.actual_result = result.actual_result
        defect.evidence_refs = evidence_ids
        event = "OCCURRENCE"
        if defect.status in ("RESOLVED", "CLOSED"):
            defect.status = "REOPENED"
            event = "REOPENED"
    db.add(
        DefectHistory(
            defect_id=defect_id,
            execution_id=job.id,
            event=event,
            changes={"scenario": scenario, "evidence_ids": evidence_ids},
        )
    )


def persist_results(db, job, rows):
    relative = Path(str(job.id)) / str(job.claim) / "report.json"
    target = ARTIFACT_ROOT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(rows, indent=2).encode()
    target.write_bytes(content)
    artifact = TestArtifact(
        id=uuid.uuid4(),
        test_run_id=job.id,
        kind="REPORT",
        storage_path=relative.as_posix(),
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
    )
    db.add(artifact)
    outcomes = set()
    for row in rows:
        if job.runner == "PERFORMANCE" and "performance" in row:
            measured = PerformanceStats.model_validate(row["performance"])
            db.add(PerformanceMeasurement(run_id=job.id, profile=measured.profile, observed=measured.model_dump()))
        status = ResultStatus(row["status"])
        outcomes.add(status)
        evidence_ids = [str(artifact.id)]
        for name in row.get("evidence", []):
            path = target.parent / name
            kind = {".png": "SCREENSHOT", ".zip": "TRACE"}.get(path.suffix)
            if not kind or path.name != name or not path.is_file() or path.is_symlink():
                continue
            if path.stat().st_size > 10_000_000:
                continue
            attachment = TestArtifact(
                id=uuid.uuid4(),
                test_run_id=job.id,
                kind=kind,
                storage_path=(relative.parent / name).as_posix(),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                size_bytes=path.stat().st_size,
            )
            db.add(attachment)
            evidence_ids.append(str(attachment.id))
        result = TestResult(
            test_run_id=job.id,
            test_case_id=job.test_case_id,
            test_case_version=1,
            test_case_snapshot={"scenario": row["scenario"], "runner": job.runner},
            status=status,
            expected_result=row["expected"],
            actual_result=row["actual"],
            duration_ms=row.get("duration_ms"),
            failure_category=row.get("category"),
            artifact_refs=evidence_ids,
        )
        db.add(result)
        if status == ResultStatus.FAILED and row.get("category") == "ASSERTION":
            record_failure(db, job, result, evidence_ids)
    if not rows or ResultStatus.ERROR in outcomes:
        finish(db, job, JobStatus.ERROR, "RUNNER_ERROR")
    elif ResultStatus.FAILED in outcomes:
        finish(db, job, JobStatus.FAILED)
    else:
        finish(db, job, JobStatus.PASSED)

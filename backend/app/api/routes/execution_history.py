"""Read-only test run history and derived dashboard metrics."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.test_run import RunSource, RunStatus, TestResult, TestRun
from backend.app.security.dependencies import (
    allowed_project_ids,
    ensure_project_access,
    get_current_principal,
)
from backend.app.security.principal import Principal
from backend.app.services.execution_metrics import metrics as execution_metrics

router = APIRouter(tags=["execution history"])


def summary(db, run):
    grouped = db.execute(
        select(TestResult.status, func.count(TestResult.id))
        .where(TestResult.test_run_id == run.id)
        .group_by(TestResult.status)
    ).all()
    counts = {status.value: count for status, count in grouped}
    total, passed, failed, skipped = (
        sum(counts.values()),
        counts.get("PASSED", 0),
        counts.get("FAILED", 0),
        counts.get("SKIPPED", 0),
    )
    eligible = total - skipped
    duration = (
        db.scalar(select(func.coalesce(func.sum(TestResult.duration_ms), 0)).where(TestResult.test_run_id == run.id))
        or 0
    )
    return {
        "id": run.id,
        "project_id": run.project_id,
        "suite_id": run.suite_id,
        "environment_id": run.environment_id,
        "status": run.status,
        "engine_type": run.engine_type,
        "source": run.source,
        "is_synthetic": run.source == RunSource.SYNTHETIC,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "total_tests": total,
        "passed_tests": passed,
        "failed_tests": failed,
        "skipped_tests": skipped,
        "pass_percentage": round(passed * 100 / eligible, 2) if eligible else None,
        "duration_ms": duration,
    }


@router.get("/test-runs")
def list_runs(
    project_id: uuid.UUID | None = None,
    suite_id: uuid.UUID | None = None,
    status: RunStatus | None = None,
    source: RunSource | None = None,
    origin: str | None = Query(None, pattern="^(LOCAL_CLI|CELERY)$"),
    created_after: datetime | None = None,
    created_before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    allowed = allowed_project_ids(db, principal)
    q, count = select(TestRun), select(func.count()).select_from(TestRun)
    conditions = []
    if principal.is_demo:
        conditions.append(TestRun.source == RunSource.SYNTHETIC)
    if allowed is not None:
        conditions.append(TestRun.project_id.in_(allowed))
    if project_id:
        conditions.append(TestRun.project_id == project_id)
    if suite_id:
        conditions.append(TestRun.suite_id == suite_id)
    if status:
        conditions.append(TestRun.status == status)
    if source:
        conditions.append(TestRun.source == source)
    if origin:
        conditions.append(TestRun.execution_origin == origin)
    if created_after:
        conditions.append(TestRun.created_at >= created_after)
    if created_before:
        conditions.append(TestRun.created_at <= created_before)
    for condition in conditions:
        q, count = q.where(condition), count.where(condition)
    rows = list(db.scalars(q.order_by(TestRun.created_at.desc()).limit(limit).offset(offset)))
    return {
        "items": [summary(db, run) for run in rows],
        "total": db.scalar(count) or 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/test-runs/{run_id}")
def get_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    run = db.get(TestRun, run_id)
    if run is None or (principal.is_demo and run.source != RunSource.SYNTHETIC):
        raise HTTPException(404, "Run not found")
    ensure_project_access(db, principal, run.project_id)
    return summary(db, run)


@router.get("/test-runs/{run_id}/results")
def list_results(
    run_id: uuid.UUID,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    run = db.get(TestRun, run_id)
    if run is None or (principal.is_demo and run.source != RunSource.SYNTHETIC):
        raise HTTPException(404, "Run not found")
    ensure_project_access(db, principal, run.project_id)
    q = select(TestResult).where(TestResult.test_run_id == run_id).order_by(TestResult.created_at)
    rows = list(db.scalars(q.limit(limit).offset(offset)))
    total = db.scalar(select(func.count()).select_from(TestResult).where(TestResult.test_run_id == run_id)) or 0
    return {
        "items": rows,
        "total": total,
        "source": run.source,
        "is_synthetic": run.source == RunSource.SYNTHETIC,
        "limit": limit,
        "offset": offset,
    }


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db), principal: Principal = Depends(get_current_principal)):
    allowed = allowed_project_ids(db, principal)
    q = select(TestRun)
    if allowed is not None:
        q = q.where(TestRun.project_id.in_(allowed))
    if principal.is_demo:
        q = q.where(TestRun.source == RunSource.SYNTHETIC)
    runs = list(db.scalars(q))
    metrics = [summary(db, r) for r in runs if r.engine_type not in {"CHECKOUT_DEFECT", "CHECKOUT_FIXED"}]

    def aggregate(rows):
        total = sum(r["total_tests"] for r in rows)
        passed = sum(r["passed_tests"] for r in rows)
        skipped = sum(r["skipped_tests"] for r in rows)
        eligible = total - skipped
        return {
            "run_count": len(rows),
            "total_tests": total,
            "passed_tests": passed,
            "failed_tests": sum(r["failed_tests"] for r in rows),
            "skipped_tests": skipped,
            "pass_percentage": round(100 * passed / eligible, 2) if eligible else None,
            "duration_ms": sum(r["duration_ms"] for r in rows),
        }

    return {
        "actual": aggregate([r for r in metrics if not r["is_synthetic"]]),
        "execution_metrics": execution_metrics(db, principal),
        "synthetic_demo": aggregate([r for r in metrics if r["is_synthetic"]]),
    }

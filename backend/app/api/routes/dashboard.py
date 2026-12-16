"""Project scoped executive dashboard aggregates with separately sourced demo data."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.execution import Defect, ExecutionJob, WorkerHeartbeat
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.test_case import TestCase, TestCaseStatus
from backend.app.models.test_run import ResultStatus, RunSource, TestResult, TestRun
from backend.app.models.user import UserRole
from backend.app.security.dependencies import allowed_project_ids, ensure_project_access, get_current_principal
from backend.app.security.principal import Principal
from backend.app.services.executions import DEMO_RUNNERS

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
OPEN = ("OPEN", "REOPENED", "INVESTIGATING")


def series(rows):
    return [{"name": key, "value": value} for key, value in rows]


@router.get("/overview")
def overview(
    project_id: uuid.UUID | None = None,
    days: int | None = Query(None, ge=1, le=365),
    db: Session = Depends(get_db),
    actor: Principal = Depends(get_current_principal),
):
    now = datetime.now(UTC)
    if project_id:
        ensure_project_access(db, actor, project_id)
    allowed = allowed_project_ids(db, actor)
    projects = select(Project.id).where(Project.status == ProjectStatus.ACTIVE)
    if project_id:
        projects = projects.where(Project.id == project_id)
    if allowed is not None:
        projects = projects.where(Project.id.in_(allowed))

    cutoff = now - timedelta(days=days) if days else None
    source = RunSource.SYNTHETIC if actor.is_demo else RunSource.EXECUTION
    run_scope = [
        TestRun.project_id.in_(projects),
        TestRun.source == source,
        TestRun.engine_type.not_in(DEMO_RUNNERS),
    ]
    if cutoff:
        run_scope.append(TestRun.created_at >= cutoff)
    test_cases = db.scalar(
        select(func.count())
        .select_from(TestCase)
        .where(TestCase.project_id.in_(projects), TestCase.status != TestCaseStatus.ARCHIVED)
    )
    count, average = db.execute(
        select(func.count(), func.avg(TestRun.duration_ms)).select_from(TestRun).where(*run_scope)
    ).one()
    results = select(TestResult.status, func.count()).join(TestRun, TestRun.id == TestResult.test_run_id)
    outcome = dict(db.execute(results.where(*run_scope).group_by(TestResult.status)).all())
    eligible = sum(outcome.values()) - outcome.get(ResultStatus.SKIPPED, 0)
    passed = outcome.get(ResultStatus.PASSED, 0)
    failed = outcome.get(ResultStatus.FAILED, 0)
    status = db.execute(select(TestRun.status, func.count()).where(*run_scope).group_by(TestRun.status)).all()
    engine = db.execute(select(TestRun.engine_type, func.count()).where(*run_scope).group_by(TestRun.engine_type)).all()
    day = func.to_char(func.timezone("UTC", TestRun.created_at), "YYYY-MM-DD")
    trend = db.execute(select(day, func.count()).where(*run_scope).group_by(day).order_by(day)).all()
    recent = db.scalars(select(TestRun).where(*run_scope).order_by(TestRun.created_at.desc(), TestRun.id).limit(8))

    severities, defects, queues = [], [], []
    open_count, critical_count, workers, quality = None, None, None, None
    if not actor.is_demo:
        genuine_jobs = select(ExecutionJob.id).where(ExecutionJob.runner.not_in(DEMO_RUNNERS))
        defect_scope = [
            Defect.project_id.in_(projects),
            Defect.execution_id.is_(None) | Defect.execution_id.in_(genuine_jobs),
        ]
        if cutoff:
            defect_scope.append(Defect.created_at >= cutoff)
        severities = db.execute(
            select(Defect.severity, func.count())
            .where(*defect_scope, Defect.status.in_(OPEN))
            .group_by(Defect.severity)
        ).all()
        open_count = sum(value for _, value in severities)
        critical_count = dict(severities).get("CRITICAL", 0)
        defects = db.scalars(
            select(Defect).where(*defect_scope).order_by(Defect.updated_at.desc(), Defect.id).limit(5)
        ).all()
        if actor.role in (UserRole.ADMIN, UserRole.ENGINEER):
            queues = db.execute(
                select(WorkerHeartbeat.queue, func.count())
                .where(WorkerHeartbeat.seen_at >= now - timedelta(seconds=15))
                .group_by(WorkerHeartbeat.queue)
            ).all()
            workers = sum(value for _, value in queues)
        quality_counts = dict(
            db.execute(
                results.where(*run_scope, TestRun.engine_type.in_(("DATABASE", "DATA_QUALITY"))).group_by(
                    TestResult.status
                )
            ).all()
        )
        if quality_counts:
            quality = {"checks": sum(quality_counts.values()), "flagged": quality_counts.get(ResultStatus.FAILED, 0)}

    return {
        "synthetic": actor.is_demo,
        "test_cases": test_cases,
        "executions": count,
        "passed": passed,
        "failed": failed,
        "pass_percentage": round(passed * 100 / eligible, 2) if eligible else None,
        "open_defects": open_count,
        "critical_defects": critical_count,
        "active_workers": workers,
        "average_duration_ms": round(float(average), 2) if average is not None else None,
        "worker_queues": series(
            [("Browser" if queue.endswith(".browser") else "General", total) for queue, total in queues]
        ),
        "statuses": series(status),
        "engines": series(engine),
        "severities": series(severities),
        "trend": series(trend),
        "recent_executions": [
            {
                "id": row.id,
                "project_id": row.project_id,
                "engine": row.engine_type,
                "status": row.status,
                "created_at": row.created_at,
                "duration_ms": row.duration_ms,
            }
            for row in recent
        ],
        "recent_defects": [
            {
                "id": row.id,
                "title": row.title,
                "severity": row.severity,
                "status": row.status,
                "occurrence_count": row.occurrence_count,
            }
            for row in defects
        ],
        "data_quality": quality,
    }

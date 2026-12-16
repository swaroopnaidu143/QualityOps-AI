"""Aggregates over authorized execution and defect records."""

from datetime import timedelta

from sqlalchemy import func, select

from backend.app.api.routes.executions import project_scope, serialize_job
from backend.app.models.execution import Defect, DefectHistory, ExecutionJob, WorkerHeartbeat
from backend.app.models.test_run import TestRun
from backend.app.services.executions import ACTIVE, DEMO_RUNNERS, now


def metrics(db, actor):
    scope = project_scope(db, actor, ExecutionJob.project_id)
    genuine = ExecutionJob.runner.not_in(DEMO_RUNNERS)
    jobs = select(ExecutionJob, TestRun).join(TestRun, TestRun.id == ExecutionJob.id).where(scope, genuine)
    counts = dict(
        db.execute(select(ExecutionJob.status, func.count()).where(scope, genuine).group_by(ExecutionJob.status)).all()
    )
    average = db.scalar(
        select(func.avg(TestRun.duration_ms)).join(ExecutionJob, ExecutionJob.id == TestRun.id).where(scope, genuine)
    )
    recent = db.execute(jobs.order_by(ExecutionJob.created_at.desc()).limit(10))
    defect_scope = project_scope(db, actor, Defect.project_id)
    genuine_defects = Defect.execution_id.is_(None) | Defect.execution_id.in_(select(ExecutionJob.id).where(genuine))
    defects = dict(
        db.execute(
            select(Defect.status, func.count()).where(defect_scope, genuine_defects).group_by(Defect.status)
        ).all()
    )
    critical = db.scalar(
        select(func.count())
        .select_from(Defect)
        .where(
            defect_scope,
            genuine_defects,
            Defect.severity == "CRITICAL",
            Defect.status.in_(("OPEN", "REOPENED", "INVESTIGATING")),
        )
    )
    day = func.date_trunc("day", DefectHistory.created_at, "UTC")
    trend = db.execute(
        select(day, func.count())
        .join(Defect, Defect.id == DefectHistory.defect_id)
        .where(
            defect_scope,
            genuine_defects,
            DefectHistory.created_at >= now() - timedelta(days=30),
            DefectHistory.event.in_(("CREATED", "OCCURRENCE", "REOPENED")),
        )
        .group_by(day)
        .order_by(day)
    ).all()
    return {
        "total_executions": sum(counts.values()),
        "queued_jobs": counts.get("QUEUED", 0),
        "running_jobs": counts.get("RUNNING", 0),
        "completed_jobs": sum(value for key, value in counts.items() if key not in ACTIVE),
        "failed_executions": counts.get("FAILED", 0),
        "average_duration_ms": round(float(average), 2) if average is not None else None,
        "active_workers": 0
        if actor.is_demo
        else db.scalar(
            select(func.count())
            .select_from(WorkerHeartbeat)
            .where(WorkerHeartbeat.seen_at >= now() - timedelta(seconds=15))
        ),
        "open_defects": sum(defects.get(state, 0) for state in ("OPEN", "REOPENED", "INVESTIGATING")),
        "critical_defects": critical,
        "resolved_defects": defects.get("RESOLVED", 0) + defects.get("CLOSED", 0),
        "defect_occurrence_trend": [{"day": key, "occurrences": count} for key, count in trend],
        "recent_executions": [serialize_job(job, run) for job, run in recent],
    }

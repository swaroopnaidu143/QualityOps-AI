"""Bounded reports from authorized records and published demo aggregates."""

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from html import escape
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, select

from backend.app.api.routes.executions import Actor, Db, project_scope
from backend.app.api.routes.performance import showcase as performance_showcase
from backend.app.api.routes.showcase import snapshot
from backend.app.models.execution import Defect
from backend.app.models.insights import PerformanceMeasurement
from backend.app.models.test_run import ResultStatus, RunSource, RunStatus, TestResult, TestRun
from backend.app.security.dependencies import ensure_project_access
from backend.app.services.executions import DEMO_RUNNERS

router = APIRouter(prefix="/reports", tags=["reports"])
Kind = Literal["executions", "defects", "data-quality", "performance", "readiness"]
OPEN = ("OPEN", "REOPENED", "INVESTIGATING")
MAX_ROWS = 250


def published(kind, actor):
    data = snapshot()
    if kind == "executions":
        return ["Engine", "Checkpoint", "Recorded", "Passed", "Failed", "Skipped", "Errors", "Duration seconds"], [
            [
                row[key]
                for key in (
                    "engine",
                    "checkpoint",
                    "recorded_at",
                    "passed",
                    "failed",
                    "skipped",
                    "errors",
                    "duration_seconds",
                )
            ]
            for row in data["runs"]
        ]
    if kind == "data-quality":
        return ["Measure", "Value"], list(data["data_quality"].items())
    if kind == "defects":
        return ["Scenario", "Expected", "Observed", "Corrected"], [
            [
                "Controlled checkout fixture",
                *[data["checkout_example"][key] for key in ("expected", "observed", "corrected")],
            ]
        ]
    if kind == "performance":
        result = performance_showcase(actor)
        return ["Measure", "Value"], [("Recorded", result["recorded_at"]), *result["metrics"].model_dump().items()]
    raise HTTPException(404, "Release readiness is restricted to engineering workspaces")


def live_rows(db, actor, kind, project_id, since):
    def project_filter(column):
        scope = [project_scope(db, actor, column)]
        if project_id:
            scope.append(column == project_id)
        return scope

    runs = [
        *project_filter(TestRun.project_id),
        TestRun.source == RunSource.EXECUTION,
        TestRun.created_at >= since,
        TestRun.engine_type.not_in(DEMO_RUNNERS),
    ]
    defects = [
        *project_filter(Defect.project_id),
        Defect.created_at >= since,
        Defect.execution_id.is_(None)
        | Defect.execution_id.in_(select(TestRun.id).where(TestRun.engine_type.not_in(DEMO_RUNNERS))),
    ]
    if kind == "executions":
        rows = db.execute(
            select(
                TestRun.created_at, TestRun.engine_type, TestRun.status, TestRun.execution_origin, TestRun.duration_ms
            )
            .where(*runs)
            .order_by(TestRun.created_at.desc())
            .limit(MAX_ROWS)
        )
        return ["Recorded UTC", "Engine", "Status", "Origin", "Duration ms"], rows.all()
    if kind == "defects":
        rows = db.execute(
            select(Defect.created_at, Defect.title, Defect.severity, Defect.status, Defect.occurrence_count)
            .where(*defects)
            .order_by(Defect.created_at.desc())
            .limit(MAX_ROWS)
        )
        return ["Recorded UTC", "Title", "Severity", "Status", "Occurrences"], rows.all()
    if kind == "performance":
        fields = [
            "profile",
            "requests",
            "requests_per_second",
            "concurrent_users",
            "average_ms",
            "p50_ms",
            "p95_ms",
            "p99_ms",
            "error_rate_percent",
            "throughput_bytes_per_second",
            "duration_seconds",
        ]
        measured = db.execute(
            select(PerformanceMeasurement, TestRun)
            .join(TestRun, TestRun.id == PerformanceMeasurement.run_id)
            .where(*runs)
            .order_by(PerformanceMeasurement.created_at.desc())
            .limit(MAX_ROWS)
        )
        return ["Recorded UTC", "Origin", *fields], [
            [row.created_at, run.execution_origin, *(row.observed.get(field) for field in fields)]
            for row, run in measured
        ]
    if kind == "data-quality":
        rows = db.execute(
            select(
                TestRun.created_at,
                TestRun.execution_origin,
                TestResult.test_case_snapshot,
                TestResult.status,
                TestResult.actual_result,
            )
            .join(TestRun, TestRun.id == TestResult.test_run_id)
            .where(*runs, TestRun.engine_type.in_(("DATA_QUALITY", "DATABASE")))
            .order_by(TestRun.created_at.desc(), TestResult.id)
            .limit(MAX_ROWS)
        )
        return ["Recorded UTC", "Origin", "Rule", "Outcome", "Observation"], [
            [date, origin, case.get("scenario", case.get("title", "Recorded rule")), status, observation]
            for date, origin, case, status, observation in rows
        ]
    failed = db.scalar(
        select(func.count())
        .select_from(TestRun)
        .where(*runs, TestRun.status.in_((RunStatus.FAILED, RunStatus.ERROR, RunStatus.TIMED_OUT)))
    )
    passed = db.scalar(
        select(func.count())
        .select_from(TestResult)
        .join(TestRun, TestRun.id == TestResult.test_run_id)
        .where(*runs, TestResult.status == ResultStatus.PASSED)
    )
    critical = db.scalar(
        select(func.count()).select_from(Defect).where(*defects, Defect.status.in_(OPEN), Defect.severity == "CRITICAL")
    )
    status = (
        "Review required"
        if failed or critical
        else "No failed runs or critical defects in this window"
        if passed
        else "Insufficient recorded test evidence"
    )
    return ["Indicator", "Value"], [
        ["Result", status],
        ["Passing recorded test results", passed],
        ["Failed, errored or timed-out runs", failed],
        ["Open critical defects created in the window", critical],
        ["Decision", "An engineer must independently review release readiness."],
    ]


def text(value):
    if hasattr(value, "value"):
        value = value.value
    return "" if value is None else str(value)


def safe_csv(value):
    result = text(value)
    return (
        "'" + result
        if isinstance(value, str)
        and (result.lstrip().startswith(("=", "+", "-", "@")) or result.startswith(("\t", "\r", "\n")))
        else result
    )


@router.get("/{kind}/{file_format}")
def export(
    kind: Kind,
    file_format: Literal["csv", "html"],
    db: Db,
    actor: Actor,
    project_id: uuid.UUID | None = None,
    days: int = Query(30, ge=1, le=365),
):
    now = datetime.now(UTC)
    if project_id:
        ensure_project_access(db, actor, project_id)
    if actor.is_demo:
        columns, rows = published(kind, actor)
        origin = "Published controlled verification snapshot"
    else:
        columns, rows = live_rows(db, actor, kind, project_id, now - timedelta(days=days))
        origin = f"Authorized engineering records, last {days} days. Detail exports show at most {MAX_ROWS} rows."
    headers = {
        "Content-Disposition": f'attachment; filename="qualityops-{kind}.{file_format}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    if file_format == "csv":
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerows([["Report", kind], ["Generated UTC", now.isoformat()], ["Scope", origin], [], columns])
        writer.writerows([safe_csv(value) for value in row] for row in rows)
        return Response(stream.getvalue(), media_type="text/csv", headers=headers)
    headings = "".join(f"<th scope='col'>{escape(name)}</th>" for name in columns)
    body = "".join("<tr>" + "".join(f"<td>{escape(text(value))}</td>" for value in row) + "</tr>" for row in rows)
    report = (
        f"<!doctype html><html lang='en'><meta charset='utf-8'><title>QualityOps {kind}</title>"
        f"<h1>QualityOps {kind}</h1><p>{escape(origin)}</p><p>Generated UTC: {now.isoformat()}</p>"
        f"<table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></html>"
    )
    return Response(report, media_type="text/html", headers=headers)

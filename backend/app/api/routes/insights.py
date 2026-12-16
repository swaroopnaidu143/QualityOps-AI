"""Project scoped test suggestions and failure analysis."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from backend.app.ai.insights import Analysis, Suggestions, complete, describe, offline_analysis, offline_scenarios
from backend.app.api.routes.executions import Actor, Db, project_scope
from backend.app.core.config import Settings, get_settings
from backend.app.models.insights import Insight
from backend.app.models.test_case import TestCase, TestCaseStatus, TestPriority
from backend.app.models.test_run import ResultStatus, RunSource, TestResult, TestRun
from backend.app.security.dependencies import ensure_project_access
from backend.app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/insights", tags=["AI workspace"])


class Requirement(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    project_id: uuid.UUID
    requirement: str = Field(min_length=8, max_length=2500)


class Failure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result_id: uuid.UUID


def read_insight(row):
    return {
        key: getattr(row, key)
        for key in (
            "id",
            "project_id",
            "result_id",
            "kind",
            "provider",
            "model",
            "state",
            "input_context",
            "output",
            "reviewed_at",
            "created_at",
        )
    }


def limit(request, settings, actor):
    enforce_rate_limit(request, settings, operation="insights", identity=str(actor.user_id), limit=6)


@router.get("")
def list_insights(
    db: Db,
    actor: Actor,
    project_id: uuid.UUID | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    kind: Literal["TEST_GENERATION", "FAILURE_ANALYSIS"] | None = None,
):
    scope = [project_scope(db, actor, Insight.project_id)]
    if kind:
        scope.append(Insight.kind == kind)
    if project_id:
        scope.append(Insight.project_id == project_id)
    rows = db.scalars(select(Insight).where(*scope).order_by(Insight.created_at.desc()).offset(offset).limit(limit))
    return {
        "items": [read_insight(row) for row in rows],
        "total": db.scalar(select(func.count()).select_from(Insight).where(*scope)),
    }


@router.post("/test-generation", status_code=201)
def generate(payload: Requirement, request: Request, db: Db, actor: Actor, settings: Settings = Depends(get_settings)):
    ensure_project_access(db, actor, payload.project_id, write=True)
    limit(request, settings, actor)
    subject = describe(payload.requirement)
    result = complete(settings, "scenarios", subject, lambda: offline_scenarios(subject), Suggestions)
    row = Insight(
        project_id=payload.project_id,
        kind="TEST_GENERATION",
        state="PENDING",
        created_by=actor.user_id,
        provider=result.provider,
        model=result.model,
        output=result.output,
        input_context={"topic": subject, "fallback": result.fallback},
    )
    db.add(row)
    db.commit()
    return read_insight(row)


@router.get("/failed-results")
def failed_results(db: Db, actor: Actor, project_id: uuid.UUID, limit: int = Query(30, ge=1, le=100)):
    if actor.is_demo:
        raise HTTPException(403, "Engineering evidence is restricted")
    ensure_project_access(db, actor, project_id)
    rows = db.execute(
        select(TestResult, TestRun)
        .join(TestRun, TestRun.id == TestResult.test_run_id)
        .where(
            TestRun.project_id == project_id,
            TestRun.source == RunSource.EXECUTION,
            TestResult.status.in_((ResultStatus.FAILED, ResultStatus.ERROR)),
        )
        .order_by(TestResult.created_at.desc())
        .limit(limit)
    )
    return {
        "items": [
            {
                "id": result.id,
                "run_id": run.id,
                "engine": run.engine_type,
                "category": result.failure_category,
                "status": result.status,
                "created_at": result.created_at,
            }
            for result, run in rows
        ]
    }


@router.post("/failure-analysis", status_code=201)
def analyze(payload: Failure, request: Request, db: Db, actor: Actor, settings: Settings = Depends(get_settings)):
    evidence = db.get(TestResult, payload.result_id)
    run = db.get(TestRun, evidence.test_run_id) if evidence else None
    if not run or run.source != RunSource.EXECUTION:
        raise HTTPException(404, "Evidence not found")
    ensure_project_access(db, actor, run.project_id, write=True)
    if evidence.status not in (ResultStatus.FAILED, ResultStatus.ERROR):
        raise HTTPException(422, "Select a failed or errored result")
    limit(request, settings, actor)
    category = evidence.failure_category
    if category not in {"ASSERTION", "INFRASTRUCTURE", "DATA_QUALITY"}:
        category = "INFRASTRUCTURE" if evidence.status == ResultStatus.ERROR else "UNKNOWN"
    result = complete(settings, "failure analysis", category, lambda: offline_analysis(category), Analysis)
    row = Insight(
        project_id=run.project_id,
        result_id=evidence.id,
        kind="FAILURE_ANALYSIS",
        state="RECORDED",
        created_by=actor.user_id,
        provider=result.provider,
        model=result.model,
        output=result.output,
        input_context={"category": category, "run_id": str(run.id), "fallback": result.fallback},
    )
    db.add(row)
    db.commit()
    return read_insight(row)


@router.post("/{insight_id}/approve")
def approve(insight_id: uuid.UUID, reviewed: Suggestions, db: Db, actor: Actor):
    row = db.scalar(
        select(Insight).where(Insight.id == insight_id, project_scope(db, actor, Insight.project_id)).with_for_update()
    )
    if not row:
        raise HTTPException(404, "Suggestion not found")
    # The scoped lock stays held through case creation and review state update.
    ensure_project_access(db, actor, row.project_id, write=True)
    if row.kind != "TEST_GENERATION" or row.state != "PENDING":
        raise HTTPException(409, "This suggestion is not pending review")
    cases = [
        TestCase(
            project_id=row.project_id,
            created_by=actor.user_id,
            title=scenario.title,
            steps=[step.model_dump() for step in scenario.steps],
            expected_result=scenario.expected_result,
            test_type=scenario.category,
            status=TestCaseStatus.DRAFT,
            priority=TestPriority.MEDIUM,
            description=f"Reviewed suggestion {row.id}; source {row.provider}/{row.model}.",
        )
        for scenario in reviewed.scenarios
    ]
    db.add_all(cases)
    db.flush()
    row.state, row.reviewed_by, row.reviewed_at = "APPROVED", actor.user_id, datetime.now(UTC)
    row.output = {**row.output, "reviewed": reviewed.model_dump(), "case_ids": [str(case.id) for case in cases]}
    db.commit()
    return read_insight(row)


@router.get("/examples")
def examples(actor: Actor):
    if not actor.is_demo:
        raise HTTPException(404, "Demo example not found")
    return {**offline_scenarios("checkout").model_dump(), "analysis": offline_analysis("ASSERTION").model_dump()}

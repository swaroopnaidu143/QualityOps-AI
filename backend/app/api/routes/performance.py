"""Authorized performance runs and a separate published portfolio measurement."""

import json
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from backend.app.api.routes.executions import Actor, Db, project_scope
from backend.app.models.insights import PerformanceMeasurement
from backend.app.models.test_run import TestRun
from backend.app.schemas.performance import PerformanceStats

router = APIRouter(prefix="/performance", tags=["performance"])


@router.get("")
def results(
    db: Db,
    actor: Actor,
    project_id: uuid.UUID | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    if actor.is_demo:
        return {"items": [], "total": 0}
    filters = [project_scope(db, actor, TestRun.project_id)]
    if project_id:
        filters.append(TestRun.project_id == project_id)
    statement = select(PerformanceMeasurement, TestRun).join(TestRun, TestRun.id == PerformanceMeasurement.run_id)
    rows = db.execute(
        statement.where(*filters).order_by(PerformanceMeasurement.created_at.desc()).offset(offset).limit(limit)
    )
    count = db.scalar(
        select(func.count())
        .select_from(PerformanceMeasurement)
        .join(TestRun, TestRun.id == PerformanceMeasurement.run_id)
        .where(*filters)
    )
    return {
        "items": [
            {
                "run_id": row.run_id,
                "project_id": run.project_id,
                "origin": run.execution_origin,
                "recorded_at": row.created_at,
                "metrics": row.observed,
            }
            for row, run in rows
        ],
        "total": count,
    }


@router.get("/showcase")
def showcase(actor: Actor):
    path = Path(__file__).resolve().parents[2] / "resources" / "performance_verification.json"
    if not path.is_file():
        raise HTTPException(404, "No published measurement")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    return {
        "recorded_at": snapshot["recorded_at"],
        "origin": "CONTROLLED_LOCAL_VERIFICATION",
        "metrics": PerformanceStats.model_validate(snapshot["metrics"]),
    }

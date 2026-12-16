"""Private scrape export and scoped monitoring dashboard."""

import math
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from backend.app.api.routes.executions import Actor, Db
from backend.app.core.config import Settings, get_settings
from backend.app.models.user import UserRole
from backend.app.monitoring.metrics import health_snapshot

router = APIRouter(prefix="/monitoring", tags=["monitoring"])
internal = APIRouter(include_in_schema=False)
TARGETS = {"host": "http://127.0.0.1:9091", "compose": "http://prometheus:9090"}
QUERIES = {
    "requests_per_second": "sum(rate(qualityops_http_requests_total[5m]))",
    "errors_per_second": 'sum(rate(qualityops_http_requests_total{status_class="5xx"}[5m]))',
    "p95_seconds": "histogram_quantile(0.95, sum by (le) (rate(qualityops_http_request_seconds_bucket[5m])))",
    "cpu_cores": 'rate(process_cpu_seconds_total{job="qualityops"}[5m])',
    "memory_bytes": 'process_resident_memory_bytes{job="qualityops"}',
}


@internal.get("/internal/metrics")
def scrape(db: Db, settings: Settings = Depends(get_settings)):
    if settings.monitoring_target != "compose":
        raise HTTPException(404, "Metrics endpoint unavailable")
    health_snapshot(db, settings)
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


def point(value):
    result = float(value)
    return round(result, 5) if math.isfinite(result) else None


def history(target):
    end = int(time.time())
    values = {}
    with httpx.Client(base_url=target, timeout=1.2, trust_env=False, follow_redirects=False) as client:
        for key, expr in QUERIES.items():
            response = client.get(
                "/api/v1/query_range", params={"query": expr, "start": end - 900, "end": end, "step": 30}
            )
            response.raise_for_status()
            series = response.json()["data"]["result"]
            values[key] = (
                [{"timestamp": timestamp, "value": point(value)} for timestamp, value in series[0]["values"]]
                if series
                else []
            )
    return values


@router.get("/summary")
def summary(db: Db, actor: Actor, settings: Settings = Depends(get_settings)):
    if actor.is_demo or actor.role not in (UserRole.ADMIN, UserRole.ENGINEER):
        raise HTTPException(403, "Engineering monitoring is restricted")
    live = health_snapshot(db, settings)
    target = TARGETS.get(settings.monitoring_target)
    try:
        series = history(target) if target else None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        series = None
    return {
        **live,
        "history": series,
        "history_minutes": 15 if series is not None else None,
        "sample_source": "QualityOps API monitoring replica" if series is not None else None,
    }

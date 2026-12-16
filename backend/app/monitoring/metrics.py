"""Low cardinality API telemetry and bounded dependency probes."""

import time
from datetime import UTC, datetime, timedelta

import redis
from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import func, select, text

from backend.app.models.execution import WorkerHeartbeat

START = time.time()
REQUESTS = Counter("qualityops_http_requests", "API HTTP requests", ["status_class"])
LATENCY = Histogram(
    "qualityops_http_request_seconds",
    "HTTP request duration in seconds",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
UPTIME = Gauge("qualityops_uptime_seconds", "API process uptime in seconds")
DEPENDENCY = Gauge("qualityops_dependency_up", "Connectivity to an application dependency", ["name"])
WORKERS = Gauge("qualityops_workers_active", "Recently observed Celery workers")


def observe(status, seconds):
    REQUESTS.labels(f"{status // 100}xx").inc()
    LATENCY.observe(seconds)


def health_snapshot(db, settings):
    status = {"database": False, "redis": False}
    workers = None
    try:
        db.execute(text("SELECT 1"))
        status["database"] = True
        workers = db.scalar(
            select(func.count())
            .select_from(WorkerHeartbeat)
            .where(WorkerHeartbeat.seen_at >= datetime.now(UTC) - timedelta(seconds=15))
        )
    except Exception:
        db.rollback()
    try:
        with redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1) as client:
            status["redis"] = bool(client.ping())
    except (redis.RedisError, OSError):
        pass
    for key, value in status.items():
        DEPENDENCY.labels(key).set(int(value))
    if workers is not None:
        WORKERS.set(workers)
    uptime = max(0.0, time.time() - START)
    UPTIME.set(uptime)
    return {"uptime_seconds": round(uptime, 2), "dependencies": status, "active_workers": workers}

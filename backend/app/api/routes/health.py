"""Application and dependency health endpoints."""

import logging

import redis
from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.schemas.health import HealthRead, ReadinessRead

logger = logging.getLogger("qualityops.health")
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthRead)
def health(settings: Settings = Depends(get_settings)) -> HealthRead:
    return HealthRead(status="ok", app=settings.app_name, version=settings.app_version)


@router.get("/health/live", response_model=HealthRead)
def live(settings: Settings = Depends(get_settings)) -> HealthRead:
    return HealthRead(status="alive", app=settings.app_name, version=settings.app_version)


@router.get("/health/ready", response_model=ReadinessRead)
def ready(
    response: Response, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)
) -> ReadinessRead:
    checks = {"database": "ok", "redis": "ok"}
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db.rollback()
        checks["database"] = "unavailable"
    client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1)
    try:
        client.ping()
    except (redis.RedisError, OSError):
        checks["redis"] = "unavailable"
    finally:
        client.close()
    status_value = "ready" if all(value == "ok" for value in checks.values()) else "not_ready"
    if status_value != "ready":
        response.status_code = 503
        logger.warning("Dependency readiness check failed")
    return ReadinessRead(status=status_value, checks=checks)


@router.get("/version")
def version(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    return {"app": settings.app_name, "version": settings.app_version}

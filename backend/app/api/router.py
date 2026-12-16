"""Root API router composition."""

from fastapi import APIRouter

from backend.app.api.routes import (
    audit_logs,
    auth,
    dashboard,
    defects,
    executions,
    health,
    insights,
    monitoring,
    performance,
    projects,
    reports,
    showcase,
    users,
)
from backend.app.api.routes.execution_history import router as execution_router
from backend.app.api.routes.test_cases import router as cases_router
from backend.app.api.routes.test_collections import router as collections_router

api_router = APIRouter()
for child in (
    health.router,
    auth.router,
    users.router,
    audit_logs.router,
    projects.router,
    cases_router,
    collections_router,
    execution_router,
    executions.router,
    defects.router,
    dashboard.router,
    showcase.router,
    insights.router,
    performance.router,
    monitoring.router,
    reports.router,
):
    api_router.include_router(child)

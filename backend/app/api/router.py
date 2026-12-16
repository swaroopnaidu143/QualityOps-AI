"""Root API router composition."""

from fastapi import APIRouter

from backend.app.api.routes import health, projects

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(projects.router)

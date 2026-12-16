"""FastAPI application factory and process entry point."""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.router import api_router
from backend.app.api.routes.monitoring import internal
from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import install_exception_handlers
from backend.app.core.logging import configure_logging
from backend.app.db.session import engine
from backend.app.monitoring.metrics import observe


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Controlled test quality and operations platform API.",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.dependency_overrides[get_settings] = lambda: settings
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )

    @application.middleware("http")
    async def request_context(request: Request, call_next: Any):
        incoming = request.headers.get("X-Request-ID", "")
        valid = incoming and len(incoming) <= 128 and all(c.isalnum() or c in "-_." for c in incoming)
        request_id = incoming if valid else str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - started
        if not request.url.path.startswith("/internal/"):
            observe(response.status_code, elapsed)
        duration_ms = round(elapsed * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-MS"] = str(duration_ms)
        logging.getLogger("qualityops.requests").info(
            "Request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    install_exception_handlers(application)

    @application.get("/", tags=["root"])
    def root() -> dict[str, str]:
        return {"app": settings.app_name, "version": settings.app_version, "status": "running"}

    @application.get("/health", tags=["health"])
    def root_health() -> dict[str, str]:
        return {"status": "ok", "app": settings.app_name, "version": settings.app_version}

    application.include_router(internal)
    application.include_router(api_router, prefix=settings.api_prefix)
    return application


app = create_app()

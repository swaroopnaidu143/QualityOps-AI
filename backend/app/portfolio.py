"""Same-origin portfolio entry point for hosts that provide HTTPS."""

from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.main import app

DIST = Path("/app/frontend-dist")
app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="frontend-assets")


@app.middleware("http")
async def portfolio_frontend(request: Request, call_next):
    path = request.url.path
    if request.method in {"GET", "HEAD"} and (path in {"/", "/login", "/dashboard"} or path.startswith("/dashboard/")):
        response = FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
    else:
        response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response

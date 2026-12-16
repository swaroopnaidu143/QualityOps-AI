"""Submit a disposable engineer's bounded run over local HTTP and publish only aggregate results."""

import json
import secrets
import time
import uuid
from pathlib import Path

import httpx
from backend.app.auth.passwords import hash_password
from backend.app.core.config import get_settings
from backend.app.db.session import SessionLocal
from backend.app.models.project import Project
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.test_suite import SuiteStatus, TestSuite
from backend.app.models.user import User, UserRole
from backend.app.schemas.performance import PerformanceStats

ROOT = Path(__file__).resolve().parents[1]


def require(response, status):
    if response.status_code != status:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: HTTP {response.status_code}")
    return response.json()


def main():
    settings = get_settings()
    if settings.app_env != "development" or settings.postgres_host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("Verification requires the local development database")
    suffix = uuid.uuid4().hex
    email, password = f"performance-{suffix}@example.com", secrets.token_urlsafe(30)
    with SessionLocal.begin() as db:
        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name="Local performance verification",
            role=UserRole.ENGINEER,
        )
        project = Project(name="QualityShop performance verification", slug=f"performance-{suffix}")
        db.add_all([user, project])
        db.flush()
        suite = TestSuite(
            project_id=project.id, created_by=user.id, name="Bounded read workload", status=SuiteStatus.ACTIVE
        )
        db.add_all([suite, ProjectMembership(project_id=project.id, user_id=user.id)])
        db.flush()
        user_id, project_id, suite_id = user.id, str(project.id), str(suite.id)

    try:
        with httpx.Client(base_url="http://127.0.0.1:8100/api/v1", trust_env=False, timeout=10) as client:
            login = require(
                client.post(
                    "/auth/login",
                    headers={"Origin": "http://127.0.0.1:5174"},
                    json={"email": email, "password": password},
                ),
                200,
            )
            client.headers["Authorization"] = f"Bearer {login['access_token']}"
            job = require(
                client.post(
                    "/executions",
                    headers={"Idempotency-Key": uuid.uuid4().hex},
                    json={
                        "suite_id": suite_id,
                        "project_id": project_id,
                        "runner": "PERFORMANCE",
                        "timeout_seconds": 60,
                    },
                ),
                202,
            )
            deadline = time.monotonic() + 110
            while time.monotonic() < deadline:
                found = require(client.get(f"/executions/{job['id']}"), 200)
                if found["status"] not in {"QUEUED", "RUNNING"}:
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Performance job did not complete before the deadline")
            if found["status"] not in {"PASSED", "FAILED"}:
                raise RuntimeError(f"Worker job ended {found['status']}: {found['diagnostic']}")
            history = require(client.get("/performance", params={"project_id": project_id}), 200)
            row = next(row for row in history["items"] if row["run_id"] == job["id"])
            stats = PerformanceStats.model_validate(row["metrics"])
            safe = {"recorded_at": row["recorded_at"], "metrics": stats.model_dump()}
            (ROOT / "backend/app/resources/performance_verification.json").write_text(
                json.dumps(safe, indent=2) + "\n", encoding="utf-8"
            )
            print(json.dumps(safe, indent=2))
    finally:
        with SessionLocal.begin() as db:
            db.get(User, user_id).is_active = False


if __name__ == "__main__":
    main()

# Stage 2 testing and verification

Run from the repository root with the existing environment:

```powershell
& .\.venv\Scripts\python.exe -m pip check
& .\.venv\Scripts\python.exe -m alembic current
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m pytest --cov=backend.app --cov-report=term-missing
& .\.venv\Scripts\python.exe -m ruff check backend
& .\.venv\Scripts\python.exe -m ruff format --check backend
```

`backend/tests/unit` uses explicit service doubles and security primitive mocks. `backend/tests/security` checks password hashing, token claims/expiry, metadata sanitization and atomic rate-limit behavior including fail-closed Redis errors. Integration tests connect to the explicitly named `qualityops_test` PostgreSQL database and use real HTTP requests through FastAPI TestClient. Each API test encloses requests in a rollback-only outer database transaction; the test database schema is migrated separately with Alembic. Integration login fixtures use unique generated email addresses and generated JWT signing material. Sensitive token values are asserted in memory only and never written to reports.

The integration suite covers login, current user, cookie attributes, refresh rotation/reuse, logout, logout-all, disabled users, role and membership boundaries, demo project isolation, test definition CRUD, historical snapshots, execution aggregation, audit filtering, schema rejection, and cross-project links. The test harness disables endpoint rate counters for repeatability; rate-limit semantics are verified by isolated Redis client doubles. It does not flush Redis or create public network traffic.

For actual local HTTP smoke tests, start Redis/PostgreSQL, run `alembic upgrade head`, create an administrator interactively, then start Uvicorn and use a temporary generated account/project. Do not print access tokens or local `.env` values. The verification report records exact outcomes and warnings from the final run.

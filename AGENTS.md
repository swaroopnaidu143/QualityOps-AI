# QualityOps AI Engineering Instructions

## Repository isolation
- Work only in this repository root. Never read or modify sibling projects such as FinGuard360.
- Preserve existing user files and credentials. Never remove Docker volumes or unrelated containers.
- Do not push, publish, deploy, or connect to public test targets without an explicit task.

## Python and dependency management
- Use `.venv\Scripts\python.exe` on Windows. Do not install packages globally.
- Keep runtime pins in `requirements.txt` and development pins in `requirements-dev.txt`.
- Use SQLAlchemy 2.x and Pydantic v2 patterns. Database schema changes require Alembic revisions.
- PostgreSQL is the application database. Do not silently substitute SQLite.

## Secrets and data safety
- Keep actual local secrets in the ignored project-root `.env`; never print, commit, or log them.
- Keep `.env.example` sanitized. Do not place credentials in source, reports, screenshots, or exception messages.
- Do not contact environment URLs automatically. Test execution requires explicit controlled-target policy.

## Engineering conventions
- Keep API, schemas, services, repositories, and models separated.
- Validate at the API boundary and return sanitized, request-correlated errors.
- Add meaningful tests for behavior changes. Distinguish mocked tests from real PostgreSQL integration tests.
- Run Ruff and relevant pytest checks when asked to verify changes.
- Keep CORS explicit and bind local services to loopback by default.
- Authentication dependencies must verify both token claims and the live PostgreSQL session/account. Roles and membership are always read from persisted records, never trusted from request fields.
- Refresh tokens are cookie-only, HttpOnly, Secure outside local development, rotated on every refresh, and persisted only as hashes. Keep exact Origin checks on cookie-consuming operations.
- Keep demo principals read-only and scoped to a designated demo-visible project. Synthetic run history must remain separately labeled from actual runs.
- Test specifications are inert data. Do not add execution routes, arbitrary command/script evaluation, SQL execution, or automatic requests to stored environment URLs in Stage 2.
- New schema changes must be incremental Alembic migrations from the actual head, reviewed before applying to the development and explicitly isolated `qualityops_test` databases.
- Database integration tests must use a dedicated PostgreSQL database and rollback-safe transactions. Do not flush Redis; use unique namespaced keys or mocks.
- Apply project-level authorization in both lookup/query scope and service operations. Avoid leaking project existence through collection counts, search or filters.
- Audit metadata is allowlisted and must never contain raw passwords, tokens, cookies, DSNs, or infrastructure credentials.

## Reporting
- Mark work complete only after it has been executed and verified.
- Report actual test counts, coverage, and infrastructure state. Never fabricate metrics or claim skipped checks passed.
- Bootstrap administrators only through the hidden interactive password prompt at `python -m backend.app.scripts.create_admin`; never add default credentials.

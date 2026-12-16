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

## Reporting
- Mark work complete only after it has been executed and verified.
- Report actual test counts, coverage, and infrastructure state. Never fabricate metrics or claim skipped checks passed.
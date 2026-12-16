# Backend architecture

The HTTP layer is in `backend/app/api`. Pydantic schemas validate inputs, services apply business rules, repositories persist records, and SQLAlchemy models define PostgreSQL data. `create_app` assembles FastAPI with CORS, request IDs, duration headers and sanitized exception responses.

Configuration is read from the project-root `.env` using Pydantic Settings. Secret fields use `SecretStr`; logs allowlist request metadata. Database sessions roll back on exceptions and close at request end. The engine uses connection pre-ping, bounded pool settings and PostgreSQL's psycopg driver.

Alembic is the only application schema lifecycle mechanism. Do not call `metadata.create_all` from application startup. Test-environment URLs are data only; this stage contains no code that calls those URLs.

Project delete is an archive operation setting status to `archived`. Database foreign keys and uniqueness constraints protect environment ownership and project slugs.

Stage 2 adds stateless access JWTs backed by revocable PostgreSQL sessions, hashed refresh-token rotation, role and membership authorization, audit events, and versioned test-management records. See the [authentication architecture](authentication.md) and [database architecture](database.md). Stage 2 does not execute stored environment URLs or test steps.

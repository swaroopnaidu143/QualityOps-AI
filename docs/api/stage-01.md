# Stage 1 API

Base path for versioned endpoints: `/api/v1`.

Health: `GET /health`, `GET /api/v1/health`, `GET /api/v1/health/live`, `GET /api/v1/health/ready`, and `GET /api/v1/version`. Readiness checks PostgreSQL and Redis with bounded connection timeouts and returns 503 if either check fails.

Project CRUD: `POST/GET /api/v1/projects`, `GET/PATCH/DELETE /api/v1/projects/{project_id}`. List parameters are `limit` (1�w^~)�w100), `offset` (0+), `search`, and `status` (active/archived). DELETE archives the record. Mutation and read routes for projects are available only in local development until Stage 2 authentication is ready.

Errors use an `error` object with a stable code, message and request ID. Validation responses omit submitted input values. API docs are served at `/docs` and `/redoc`.
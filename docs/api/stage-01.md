# Stage 1 API foundation

Base path for versioned endpoints: `/api/v1`.

Health routes include `GET /health`, `GET /api/v1/health`, `/health/live`, `/health/ready`, and `/version`. Readiness checks PostgreSQL and Redis with bounded timeouts and returns 503 if either required dependency is unavailable.

Project routes are `POST/GET /api/v1/projects` and `GET/PATCH/DELETE /api/v1/projects/{project_id}`. List parameters include `limit` (1–100), `offset`, `search`, and `status` (active/archived). DELETE archives the project.

Stage 2 now requires authentication for project reads, ADMIN for project mutations, and membership-scoped reads for non-admin users. See [Stage 2 API](stage-02.md) for the complete authorization and endpoint reference.

Errors use an `error` object with a stable code, message and request ID. Validation responses omit submitted input values. API documentation is served at `/docs` and `/redoc`.

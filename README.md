# QualityOps AI

QualityOps AI is a portfolio project for controlled test automation and quality operations. The long-term product combines UI/API/database testing, monitored execution, defect workflows and assisted failure analysis.

## Stage 1 status

Stage 1 provides a FastAPI backend foundation, PostgreSQL and Redis configuration, two database models with an Alembic migration, development-only project CRUD, dependency health checks, local Docker Compose infrastructure, scripts and automated verification. Authentication, execution engines, frontend, AI workflows and public demos are future stages.

## Technology

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, PostgreSQL 16, Redis 7, Docker Compose, Pytest, Ruff and mypy.

## Architecture

```mermaid
flowchart LR
    Browser[Local browser / frontend] -->|HTTP localhost:8100| API[FastAPI]
    API --> Service[Project service]
    Service --> Repo[Project repository]
    Repo --> DB[(PostgreSQL)]
    API --> Cache[(Redis health check)]
    Migration[Alembic] --> DB
    Compose[Docker Compose] --> DB
    Compose --> Cache
```

## Windows setup

From PowerShell at the repository root:

```powershell
.\scripts\setup.ps1
```

Setup uses the existing `.venv`, installs pinned project dependencies and creates unique local secrets only when a secret is missing or still a sample placeholder. The actual `.env` is ignored by Git.

## Environment configuration

Review `.env.example` for supported keys. Local defaults use PostgreSQL on 5433, Redis on 6380 and the backend on 8100. Host ports bind to loopback. Keep real values in `.env`; never commit or print it. Compose uses its own internal service names and ports.

## Docker services

```powershell
.\scripts\start-infra.ps1
docker compose ps
```

This starts only the project PostgreSQL and Redis services. Persistent data is stored in the named `qualityopsai_postgres_data` and `qualityopsai_redis_data` volumes. To stop services without deleting data:

```powershell
.\scripts\stop-infra.ps1
```

## Migrations and backend

After PostgreSQL is healthy:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\scripts\start-backend.ps1
```

The backend listens at [http://127.0.0.1:8100](http://127.0.0.1:8100). An optional containerized backend is available with the `app` profile after database and Redis are running:

```powershell
docker compose --profile app up -d --build backend
```

## API

| Method | Path | Description |
|---|---|---|
| GET | `/` | Application identity |
| GET | `/health` | Root health |
| GET | `/api/v1/health` | API health |
| GET | `/api/v1/health/live` | Liveness |
| GET | `/api/v1/health/ready` | PostgreSQL and Redis readiness |
| GET | `/api/v1/version` | Version |
| POST | `/api/v1/projects` | Create project (local development only) |
| GET | `/api/v1/projects` | List, search and filter projects |
| GET | `/api/v1/projects/{project_id}` | Retrieve project |
| PATCH | `/api/v1/projects/{project_id}` | Update project |
| DELETE | `/api/v1/projects/{project_id}` | Archive project |

Swagger UI: [http://127.0.0.1:8100/docs](http://127.0.0.1:8100/docs)  
ReDoc: [http://127.0.0.1:8100/redoc](http://127.0.0.1:8100/redoc)

Project management routes are disabled outside `APP_ENV=development` until authentication is added. Environment base URLs are stored as metadata and are never contacted by Stage 1.

## Testing and quality

```powershell
.\scripts\run-tests.ps1
.\.venv\Scripts\python.exe -m ruff check backend
.\.venv\Scripts\python.exe -m ruff format --check backend
.\.venv\Scripts\python.exe -m pip check
```

API unit tests use service and dependency doubles. PostgreSQL integration checks are skipped unless `QUALITYOPS_TEST_DATABASE_URL` explicitly names a dedicated test database; they never run destructive schema setup against the development database.

## Limitations and roadmap

Stage 1 has no authentication, frontend, public demo, test execution, workers, browser drivers, performance engine, AI provider, CI pipeline or Grafana/Prometheus runtime. Stage 2 should introduce authentication, authorization and audit logging before expanding access to mutation APIs. Later stages can add controlled execution policies, UI/API/database runners, CI integration, dashboards, defect integrations and AI-assisted diagnostics.
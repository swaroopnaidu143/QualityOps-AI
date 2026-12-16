# QualityOps AI

QualityOps AI is a portfolio platform for controlled test automation, API validation, database quality checks, infrastructure monitoring, defect workflows, and AI-assisted failure analysis. It addresses fragmented QA workflows by organizing projects, test specifications, plans, execution history, and access controls behind one auditable backend.

## Current implementation

**Stage 1** is complete: FastAPI foundation, PostgreSQL and Redis Compose infrastructure, configuration, Alembic, and project/environment models.

**Stage 2** adds Argon2 password authentication, JWT access tokens, rotating HttpOnly refresh cookies, session revocation, roles and project membership, recruiter demo isolation, audit events, user administration, test case/suite/plan management, versioned case history, and read-only stored run metrics. No browser/API/database execution engine, frontend, public registration, or deployment is included.

## Technology and architecture

Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, PostgreSQL 16, Redis 7, PyJWT, Argon2, Pytest, and Ruff.

```mermaid
flowchart LR
    Browser[Frontend / recruiter browser] -->|Bearer access token| API[FastAPI]
    API --> Auth[Authentication and RBAC]
    Auth --> PG[(PostgreSQL)]
    API --> Cases[Test cases, suites, plans]
    Cases --> PG
    API --> History[Read-only execution history]
    History --> PG
    API --> Redis[(Redis rate limits)]
    Audit[Audit logger] --> PG
    Alembic[Alembic migrations] --> PG
    Compose[Docker Compose] --> PG
    Compose --> Redis
```

See [authentication architecture](docs/architecture/authentication.md), [database architecture](docs/architecture/database.md), and [Stage 2 API reference](docs/api/stage-02.md).

## Windows setup

From PowerShell at `C:\Users\swaro\QualityOpsAI`:

```powershell
.\scripts\setup.ps1
.\scripts\start-infra.ps1
& .\.venv\Scripts\python.exe -m alembic upgrade head
```

The setup script uses the existing `.venv`. Docker starts only this repository’s PostgreSQL and Redis services on loopback host ports 5433 and 6380. Persistent volumes are project-specific. The application uses localhost endpoints; the optional Compose backend uses container service discovery.

## Environment and administrator bootstrap

Review `.env.example`; keep real values in the ignored project-root `.env`. PostgreSQL, Redis, and JWT signing secrets are generated locally and existing non-empty values are preserved. Never commit or print `.env`.

Create the first administrator with a hidden interactive password prompt:

```powershell
& .\.venv\Scripts\python.exe -m backend.app.scripts.create_admin
```

There is no default administrator or public registration endpoint. The administrator bootstrap is idempotent and does not reset existing credentials.

## Start and verify

```powershell
& .\.venv\Scripts\python.exe -m alembic upgrade head
.\scripts\start-backend.ps1
```

The local API listens at `http://127.0.0.1:8100`. Swagger UI is at [http://127.0.0.1:8100/docs](http://127.0.0.1:8100/docs); ReDoc is at [http://127.0.0.1:8100/redoc](http://127.0.0.1:8100/redoc).

Run automated checks against the isolated `qualityops_test` database:

```powershell
& .\.venv\Scripts\python.exe -m pip check
& .\.venv\Scripts\python.exe -m pytest -q
& .\.venv\Scripts\python.exe -m pytest --cov=backend.app --cov-report=term-missing
& .\.venv\Scripts\python.exe -m ruff check backend
& .\.venv\Scripts\python.exe -m ruff format --check backend
```

To seed local synthetic recruiter content, first create an admin, then explicitly enable the feature for the seeding command only:

```powershell
$env:DEMO_ENABLED = 'true'
& .\.venv\Scripts\python.exe -m backend.app.scripts.seed_demo
Remove-Item Env:DEMO_ENABLED
```

The demo endpoint remains disabled by default until `DEMO_ENABLED=true` is explicitly configured. Synthetic run history is labeled and separated from actual execution metrics. Demo sessions are read-only, viewer-equivalent, and scoped to the designated demo project.

## API overview

| Area | Main endpoints |
|---|---|
| Health | `/health`, `/api/v1/health/ready`, `/api/v1/health/live`, `/api/v1/version` |
| Authentication | `/api/v1/auth/login`, `/refresh`, `/logout`, `/logout-all`, `/me`, `/demo` |
| Users and audit | `/api/v1/users`, `/api/v1/audit-logs` |
| Projects | `/api/v1/projects` and `/api/v1/projects/{project_id}` |
| Test definitions | `/api/v1/test-cases`, `/api/v1/test-suites`, `/api/v1/test-plans` |
| History and summary | `/api/v1/test-runs`, `/api/v1/dashboard/summary` |

Access control, roles, filters, response semantics, and full endpoint methods are documented in [docs/api/stage-02.md](docs/api/stage-02.md).

## Known limitations and roadmap

Stored environment URLs are inert metadata; no API call triggers a network request to them. Stage 2 does not start test runs and does not evaluate steps as code or SQL. Demo content is synthetic. The frontend, UI/API/database/performance engines, background workers, AI integration, monitoring dashboards, CI/CD and deployment remain future stages. Public deployment is not enabled.
# Stage 3 local automation

Stage 3 adds the isolated QualityShop sample store, HTTPX API automation, Chromium Playwright UI automation, PostgreSQL data-quality rules, evidence reports and trusted result persistence. Start the local sample with `./scripts/start-sample-app.ps1`; run core checks with `./scripts/verify-stage3.ps1`. Swagger is at `http://127.0.0.1:8200/docs`.

UCI Online Retail ingestion is explicitly separate: `./scripts/import-retail-data.ps1 -FullDataset`. The workbook is expected at `C:\Users\swaro\QualityOpsAI-Datasets\raw\online_retail\Online Retail.xlsx`; it is read-only and excluded from Git and Docker context. Attribution: Chen (2015), UCI Machine Learning Repository, DOI 10.24432/C5BW33, CC BY 4.0. See [Stage 3 testing](docs/testing/stage-03.md) and [automation architecture](docs/architecture/automation.md).

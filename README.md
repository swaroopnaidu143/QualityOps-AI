# QualityOps AI

[Source on GitHub](https://github.com/swaroopnaidu143/QualityOpsAI) · [CI runs](https://github.com/swaroopnaidu143/QualityOpsAI/actions/workflows/qualityops-ci.yml)

**QualityOps AI is a test automation, API validation, data quality, and infrastructure monitoring platform.** It brings test specifications, controlled test runs, failure evidence, and defect follow-up into one workspace.

Built by Palli Satya Swaroop Naidu.

## The problem

A failed test is often split across a CI log, a screenshot folder, and a defect tracker. QualityOps ties the execution, result, and permitted evidence together. The controlled QualityShop example detects a checkout that returned **$900 instead of $800**. The corrected path returns **$800**. Repeat assertion failures can update one defect while preserving the history.

## What is included

- React and TypeScript workspace with project, test case, suite, plan, result, defect, and administration views.
- FastAPI, PostgreSQL, Redis, and Celery for scoped execution, retry, cancellation, and result persistence.
- Controlled HTTPX API checks, Chromium automation, PostgreSQL rule checks, and a bounded Locust workload.
- AI assisted test drafts and failure hypotheses with an explicitly labeled deterministic fallback. Engineers review suggestions before draft cases are created.
- Private Prometheus and Grafana monitoring, plus scoped CSV and HTML reports.
- A password-free recruiter workspace with separate synthetic records and sanitized copies of verified historical results.

## Architecture

```mermaid
flowchart LR
    UI[React workspace] --> API[FastAPI]
    API --> PG[(PostgreSQL)]
    API --> Redis[(Redis)]
    PG --> Dispatcher[Durable dispatcher]
    Dispatcher --> Redis
    Redis --> Workers[Celery general and Chromium workers]
    Workers --> Shop[Private QualityShop]
    Shop --> Retail[(Isolated sample database)]
    Workers --> PG
    Workers --> Artifacts[Private evidence storage]
    API --> AI[Offline rules or configured LLM]
    Monitor[Private Prometheus] --> API
    Grafana[Private Grafana] --> Monitor
```

```mermaid
erDiagram
    PROJECTS ||--o{ TEST_CASES : contains
    TEST_CASES ||--o{ TEST_CASE_VERSIONS : snapshots
    PROJECTS ||--o{ TEST_SUITES : defines
    PROJECTS ||--o{ TEST_PLANS : defines
    TEST_SUITES ||--o{ TEST_RUNS : executed
    TEST_RUNS ||--o| EXECUTION_JOBS : queues
    TEST_RUNS ||--o{ TEST_RESULTS : records
    TEST_RUNS ||--o{ TEST_ARTIFACTS : references
    TEST_RUNS ||--o| PERFORMANCE_MEASUREMENTS : measures
    PROJECTS ||--o{ DEFECTS : tracks
    DEFECTS ||--o{ DEFECT_HISTORY : preserves
    PROJECTS ||--o{ INSIGHTS : stores
    TEST_RESULTS o|--o{ INSIGHTS : informs
```

## Run locally

Requires Windows PowerShell, Python 3.12, Node.js 24 or newer, npm, and Docker Desktop with Linux containers. From the repository root:

```powershell
.\scripts\setup.ps1
.\scripts\setup-stage3.ps1
.\scripts\start-frontend.ps1 -Demo
```

Open [the local website](http://127.0.0.1:5174), or use [Swagger](http://127.0.0.1:8100/docs). **Explore Live Demo** needs no account.

```powershell
# Start queue workers for engineering execution
.\scripts\start-workers.ps1

# Run the controlled checkout workflow
.\scripts\demo-execution.ps1

# Optional bounded performance verification and private monitoring
.\scripts\verify-performance-release.ps1
.\scripts\start-monitoring.ps1
```

To show monitoring history in the host API workspace, set `MONITORING_TARGET=host` for a new backend process before starting it. The monitoring replica, Prometheus, and Grafana bind to loopback. The JSON metric snapshot stays useful on a hosted portfolio even when local workers are offline.

Use [the deployment guide](docs/deployment/portfolio.md) for Railway variables, local Compose, network layout, and approval prerequisites. Use [the verification notes](docs/PROGRESS.md) for measured results and the [career guide](docs/CAREER.md) for a demo script and interview preparation.

## Verified examples

| Evidence | Recorded result |
| --- | ---: |
| Backend regression | 174 passed, 85% line coverage |
| API automation scenarios | 38 passed |
| Chromium scenarios | 22 passed |
| Historical and operational quality rules | 25 |
| UCI source rows reconciled | 541,909 |
| Candidate duplicate groups and extra rows | 4,881 groups and 5,270 extra rows |
| Missing customer IDs | 135,080 |
| QualityShop catalog performance | 26 requests, 0 errors, 2 users, 77 ms p95 |

These are local engineering measurements, not production traffic. Independent changes and release verification are recorded in the progress notes.

## Security and trade-offs

- Access tokens stay in memory. Refresh credentials use rotating HttpOnly cookies, with Secure required outside development. Production cookie endpoints require an exact HTTPS origin.
- Project membership and roles are enforced by the API. Demo principals can read only their designated workspace and published examples.
- Workers run a fixed catalog against a private sample target. Reporter endpoints enforce scope, escapes, and spreadsheet formula handling.
- External model requests carry predefined descriptors or result categories. Raw requirements, evidence, identifiers, and credentials stay out of requests. Hypotheses require independent verification.
- The public portfolio builds one same-origin frontend/API image. PostgreSQL and Redis remain private. Heavy workers, browser dependencies, the workbook, and monitoring can stay local. Hosted recruiter charts read reviewed aggregates.
- A full workbook COPY replay and a forced worker crash remain unverified. A bounded 5,000-row replay and live recovery from an injected expired lease were verified.

## Dataset attribution

Chen, D. (2015). *Online Retail*. UCI Machine Learning Repository. DOI [10.24432/C5BW33](https://doi.org/10.24432/C5BW33). License: CC BY 4.0. The original workbook remains outside the repository. Historical anomalies are retained and reported.

## Screenshots

![QualityOps AI recruiter dashboard](docs/screenshots/dashboard.png)

- [Landing page](docs/screenshots/landing.png), [execution history](docs/screenshots/executions.png), and [defects](docs/screenshots/defects.png)
- [Data quality findings](docs/screenshots/data-quality.png), [performance results](docs/screenshots/performance.png), and [private monitoring](docs/screenshots/monitoring.png)
- [AI test drafts](docs/screenshots/ai-testing.png) and [failure analysis](docs/screenshots/ai-analysis.png)

See the [recruiter demonstration guide](docs/recruiter-demo.md) for the walkthrough.

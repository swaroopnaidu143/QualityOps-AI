# Database architecture

PostgreSQL is the system of record. SQLAlchemy 2.x models map UUID identifiers, timezone-aware timestamps, database check/unique constraints, indexes, JSONB structured test steps, and PostgreSQL composite foreign keys. Alembic revisions are the only schema lifecycle mechanism. Application startup never calls `create_all`.

Stage 2 migration `a1a82971529d` descends from Stage 1 head `20261216_0002`; follow-up revision `175ff78bcce2` adds positive version checks for historical snapshots. The revisions add accounts and sessions, project memberships, append-only audit records, versioned cases, suites and ordered case membership, plans and ordered suite membership, plus read-only run/result history. Existing test results preserve a case version and a JSON snapshot; removing a case can null the live reference without losing the recorded expectation and actual result.

Composite foreign keys on suite/case and plan/suite associations enforce same-project links inside PostgreSQL. Run/environment also uses a composite project/environment reference. `auth_sessions` enforces that user sessions have a refresh hash and a user owner, while demo sessions have a designated project and no user or refresh token.

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : owns
    USERS ||--o{ PROJECT_MEMBERSHIPS : assigned
    PROJECTS ||--o{ PROJECT_MEMBERSHIPS : grants
    USERS ||--o{ AUDIT_LOGS : acts
    PROJECTS ||--o{ TEST_ENVIRONMENTS : defines
    PROJECTS ||--o{ TEST_CASES : contains
    TEST_CASES ||--o{ TEST_CASE_VERSIONS : snapshots
    PROJECTS ||--o{ TEST_SUITES : groups
    TEST_SUITES ||--o{ TEST_SUITE_CASES : orders
    TEST_CASES ||--o{ TEST_SUITE_CASES : included
    PROJECTS ||--o{ TEST_PLANS : plans
    TEST_PLANS ||--o{ TEST_PLAN_SUITES : orders
    TEST_SUITES ||--o{ TEST_PLAN_SUITES : included
    PROJECTS ||--o{ TEST_RUNS : records
    TEST_SUITES ||--o{ TEST_RUNS : context
    TEST_ENVIRONMENTS ||--o{ TEST_RUNS : target
    TEST_RUNS ||--o{ TEST_RESULTS : summarizes
    TEST_CASES o|--o{ TEST_RESULTS : snapshot_reference
```

## Data lifecycle

- Projects, cases, suites and plans are archived through status fields; API DELETE routes do not hard-delete them.
- Runs and results are read-only through the Stage 2 API. No route starts browser, API, database or performance execution.
- A result has a copied version and snapshot so historical output remains understandable after edits.
- Demo data is explicitly synthetic. Dashboard metrics are derived from stored results and grouped into actual and synthetic sections. Skipped outcomes are excluded from pass-percentage denominator; blocked outcomes remain in the denominator. An empty denominator returns `null`.
- Project foreign keys and unique constraints prevent duplicate membership/associations and cross-project links. Development and integration databases use separate names; tests only connect to `qualityops_test`.

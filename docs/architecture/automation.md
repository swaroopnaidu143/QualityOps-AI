# Stage 3 automation architecture

```mermaid
flowchart LR
  CLI[Trusted local PowerShell / Python CLI] --> API[HTTPX API scenarios]
  CLI --> UI[Playwright Chromium scenarios]
  CLI --> DQ[Parameterized PostgreSQL quality rules]
  API --> Shop[QualityShop localhost application]
  UI --> Shop
  Shop --> ShopDB[(Isolated QualityShop PostgreSQL)]
  DQ --> ShopDB
  DQ --> History[(UCI historical staging tables)]
  API --> Reports[Sanitized JSON / HTML / CSV reports]
  UI --> Reports
  DQ --> Reports
  Reports --> Persist[Trusted result persistence CLI]
  Persist --> OpsDB[(QualityOps test run/result/artifact tables)]
```

Automation runs only against the configured loopback QualityShop target. User-provided arbitrary URLs, SQL, shell commands, and public execution endpoints are not supported. API, Playwright and data-quality reports are generated separately and persisted through a local trusted CLI. The defect demonstration is isolated to test mode. Payments are simulated.

The UCI Online Retail workbook is staged separately from operational orders. New imports retain source values, COPY normalized batches into a connection-local staging table, and merge with source hash/row uniqueness and `ON CONFLICT DO NOTHING`. A bounded first-5,000-row COPY verification reconciles against stored rows and rolls back. The raw workbook is never copied into the repository or Docker build context.

Dataset attribution: Chen, D. (2015), *Online Retail*, UCI Machine Learning Repository, DOI [10.24432/C5BW33](https://doi.org/10.24432/C5BW33), CC BY 4.0.

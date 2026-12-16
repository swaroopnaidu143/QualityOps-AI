# Stage 3 verification

Run the bounded core checks with `./scripts/verify-stage3.ps1`. This does not import the UCI workbook. Run the separately controlled full import/reconciliation with `./scripts/import-retail-data.ps1 -FullDataset`.

Verified locally: backend regression 100 passed (87% coverage); API 38 passed; Chromium UI 22 passed; data-quality and defect checks 10 passed. API and browser counts are scenario counts, not backend unit-test counts. A 5,000-row COPY staging reconciliation passed in 743.45 ms and rolled back its transaction. The UCI workbook contains 541,909 imported source records. Historical anomalies remain preserved and visible in generated reports.

Reports are written under ignored `reports/`; execution results and evidence references are persisted to PostgreSQL. Do not place credentials in reports. The defect example is test-only and requires `QUALITYSHOP_ENV=test` plus `QUALITYSHOP_DEFECT_DEMO=true`.

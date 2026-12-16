# Stage 1 testing

The Stage 1 baseline used service doubles and mocked dependency checks; its historical measured result is retained in the Stage 1 verification report. Current tests also include real PostgreSQL-backed Stage 2 HTTP integration checks against the isolated `qualityops_test` database. The test fixture rolls back API-created rows and never substitutes SQLite.

Run `scripts/run-tests.ps1` for tests and measured coverage. Ruff is run with `ruff check backend` and `ruff format --check backend`. Distinguish mocked security rate-limit checks from live PostgreSQL HTTP integration coverage; the Stage 2 guide records the split and exact commands.

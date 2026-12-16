# Stage 1 testing

The unit/API suite uses explicit service doubles and mocked database/Redis checks. It verifies route behavior without silently replacing PostgreSQL with SQLite. The optional integration suite requires `QUALITYOPS_TEST_DATABASE_URL` to point at a dedicated PostgreSQL test database; it only performs connectivity and database-name safety assertions.

Run `scripts/run-tests.ps1` for tests and measured coverage. Ruff is run with `ruff check backend` and `ruff format --check backend`. Do not report mocked checks as PostgreSQL integration coverage. The setup report records the actual infrastructure and test outcomes.
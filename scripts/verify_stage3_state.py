"""Sanitized check of the one reviewed report cleanup and active database."""

import uuid

from sqlalchemy import text

from backend.app.db.session import engine

ERRONEOUS_RUN = uuid.UUID("75c766eb-4ec7-4dd1-9b24-ac936a744dff")


def main() -> None:
    with engine.connect() as connection:
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        run_count = connection.execute(text("SELECT count(*) FROM test_runs WHERE id = :run_id"), {"run_id": ERRONEOUS_RUN}).scalar_one()
        case_count = connection.execute(text("SELECT count(*) FROM test_cases WHERE title LIKE 'automation/data_quality/%'")).scalar_one()
    print(f"database={database}; reviewed_cleanup_run_remaining={run_count}; matching_cleanup_cases_remaining={case_count}")


if __name__ == "__main__":
    main()

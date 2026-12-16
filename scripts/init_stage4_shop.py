"""Provision an isolated database on the configured local QualityShop PostgreSQL server."""

from sample_app.config import get_settings
from sqlalchemy import create_engine, text

DATABASE = "qualityshop_stage4"


def main():
    url = get_settings().database_url
    if url.host not in {"127.0.0.1", "localhost"} or url.database == DATABASE:
        raise RuntimeError("Stage 4 provisioning requires the local QualityShop database configuration")
    engine = create_engine(url, isolation_level="AUTOCOMMIT", hide_parameters=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT pg_advisory_lock(482004)"))
            if not connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": DATABASE}):
                connection.execute(text("CREATE DATABASE qualityshop_stage4"))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

"""Apply the versioned initial QualityShop schema without touching platform DBs."""

from sqlalchemy import text

from sample_app import models  # noqa: F401
from sample_app.config import get_settings
from sample_app.database import ShopBase, engine


def main() -> None:
    host = get_settings().db_host
    if host not in {"127.0.0.1", "localhost", "qualityshop-db"}:
        raise SystemExit("Refusing to migrate a non-local QualityShop database")
    ShopBase.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS qualityshop_schema_version (version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
        )
        connection.execute(text("INSERT INTO qualityshop_schema_version(version) VALUES (1) ON CONFLICT DO NOTHING"))
        connection.execute(
            text("ALTER TABLE retail_transactions ADD COLUMN IF NOT EXISTS invoice_date_original varchar(80)")
        )
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_retail_duplicate_candidates ON retail_transactions(source_sha256, invoice_no, stock_code, quantity, unit_price, invoice_date, customer_id)"
            )
        )
        connection.execute(text("INSERT INTO qualityshop_schema_version(version) VALUES (2) ON CONFLICT DO NOTHING"))
        batches = connection.execute(
            text(
                "SELECT source_sha256, source_name, original_rows, processed_rows, created_at FROM retail_ingest_batches WHERE source_name = 'synthetic-online-retail-fixture'"
            )
        ).all()
        for digest, name, original_rows, processed_rows, created_at in batches:
            connection.execute(
                text(
                    "INSERT INTO synthetic_retail_transactions (id, source_sha256, source_row, invoice_no, stock_code, description, quantity, invoice_date, invoice_date_original, unit_price, customer_id, country, amount, row_classification) SELECT id, source_sha256, source_row, invoice_no, stock_code, description, quantity, invoice_date, invoice_date_original, unit_price, customer_id, country, amount, row_classification FROM retail_transactions WHERE source_sha256 = :digest ON CONFLICT (source_sha256, source_row) DO NOTHING"
                ),
                {"digest": digest},
            )
            connection.execute(
                text(
                    "INSERT INTO synthetic_retail_ingest_batches (id, source_sha256, source_name, original_rows, processed_rows, created_at) VALUES (gen_random_uuid(), :digest, :name, :original_rows, :processed_rows, :created_at) ON CONFLICT (source_sha256) DO NOTHING"
                ),
                {
                    "digest": digest,
                    "name": name,
                    "original_rows": original_rows,
                    "processed_rows": processed_rows,
                    "created_at": created_at,
                },
            )
            connection.execute(
                text("DELETE FROM retail_transactions WHERE source_sha256 = :digest"), {"digest": digest}
            )
            connection.execute(
                text("DELETE FROM retail_ingest_batches WHERE source_sha256 = :digest"), {"digest": digest}
            )
        connection.execute(text("INSERT INTO qualityshop_schema_version(version) VALUES (3) ON CONFLICT DO NOTHING"))
    print(
        "QualityShop schema migrations 1-3 applied or already current; synthetic history is isolated in its own tables."
    )


if __name__ == "__main__":
    main()

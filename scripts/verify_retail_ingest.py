"""Sanitized reconciliation for the real and synthetic QualityShop datasets."""

from sqlalchemy import text

from sample_app.database import engine


def main() -> None:
    with engine.connect() as connection:
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        batch = connection.execute(
            text("SELECT original_rows, processed_rows, source_sha256 FROM retail_ingest_batches WHERE source_name = 'Online Retail.xlsx' ORDER BY created_at DESC LIMIT 1")
        ).first()
        if batch:
            row_count = connection.execute(
                text("SELECT count(*) FROM retail_transactions WHERE source_sha256 = :digest"), {"digest": batch.source_sha256}
            ).scalar_one()
            counts = dict(
                connection.execute(
                    text("SELECT row_classification, count(*) FROM retail_transactions WHERE source_sha256 = :digest GROUP BY row_classification"),
                    {"digest": batch.source_sha256},
                ).all()
            )
            missing = connection.execute(
                text("SELECT count(*) FILTER (WHERE customer_id IS NULL) FROM retail_transactions WHERE source_sha256 = :digest"),
                {"digest": batch.source_sha256},
            ).scalar_one()
        else:
            row_count, counts, missing = 0, {}, 0
        synthetic_count = connection.execute(text("SELECT count(*) FROM synthetic_retail_transactions")).scalar_one()
        catalog_count = connection.execute(
            text("SELECT count(*) FROM shop_products WHERE catalog_source LIKE 'UCI Online Retail%' AND inventory_source LIKE 'synthetic generated%'")
        ).scalar_one()
    print(
        f"database={database}; source_rows={row_count}; declared_original={batch.original_rows if batch else 0}; "
        f"declared_processed={batch.processed_rows if batch else 0}; classifications={counts}; "
        f"missing_customer_ids={missing}; synthetic_fixture_rows={synthetic_count}; uci_catalog_products={catalog_count}"
    )


if __name__ == "__main__":
    main()

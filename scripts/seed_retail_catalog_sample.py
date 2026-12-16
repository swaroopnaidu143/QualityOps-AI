"""Seed products from at most the first 5,000 imported source records."""

from sqlalchemy import select

from automation.data_quality.retail_ingest import _seed_catalog
from sample_app.database import ShopSession
from sample_app.models import RetailIngestBatch, RetailTransaction

MAX_SOURCE_RECORDS = 5000


def main() -> None:
    with ShopSession.begin() as db:
        batch = db.scalar(select(RetailIngestBatch).where(RetailIngestBatch.source_name == "Online Retail.xlsx").order_by(RetailIngestBatch.created_at.desc()))
        if batch is None:
            raise SystemExit("No verified real Online Retail import batch exists.")
        sample_count = db.query(RetailTransaction.id).filter(
            RetailTransaction.source_sha256 == batch.source_sha256,
            RetailTransaction.source_row <= MAX_SOURCE_RECORDS + 1,
        ).count()
        added = _seed_catalog(db, batch.source_sha256, limit=100, max_source_row=MAX_SOURCE_RECORDS + 1)
    print(f"Catalog sample verified from {sample_count} real source records; {added} deterministic products added; inventory is synthetic.")


if __name__ == "__main__":
    main()

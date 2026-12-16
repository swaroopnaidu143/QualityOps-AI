"""Pure transformation checks for decimal, return and anomaly classification."""

import hashlib
from decimal import Decimal

from sample_app.database import ShopSession
from sample_app.models import RetailTransaction
from sqlalchemy import delete, select

from automation.data_quality.retail_ingest import (
    EXPECTED,
    _copy_transaction_batch,
    _stable_slug,
    _unique_catalog_slug,
    normalize_row,
)


def _row(invoice, quantity, price, date="2010-12-01 08:00:00"):
    return dict(zip(EXPECTED, [invoice, "A1", "fixture", quantity, date, price, None, "France"], strict=True))


def test_decimal_transaction_amount_is_exact():
    result = normalize_row(_row("10001", 3, "0.10"), "a" * 64, 2)
    assert result["amount"] == Decimal("0.30")


def test_cancellation_and_return_are_distinguished():
    cancellation = normalize_row(_row("C100", -2, "2.25"), "b" * 64, 2)
    return_row = normalize_row(_row("100", -1, "2.25"), "c" * 64, 3)
    assert cancellation["row_classification"] == "CANCELLATION"
    assert return_row["row_classification"] == "RETURN"


def test_missing_customer_is_preserved_without_invalidating_history():
    result = normalize_row(_row("100", 1, "2.25"), "d" * 64, 2)
    assert result["customer_id"] is None and result["row_classification"] == "SALE"


def test_invalid_quantity_price_and_timestamp_are_retained_as_anomalies():
    result = normalize_row(_row("100", "bad", "bad", "not-a-date"), "e" * 64, 2)
    assert result["quantity"] is None and result["unit_price"] is None
    assert result["invoice_date"] is None and result["row_classification"] == "INVALID_VALUE"


def test_normalized_stock_code_slug_collisions_get_stable_unique_suffixes():
    code_a, code_b = "15056BL", "15056BL."
    assert _stable_slug(code_a) == _stable_slug(code_b)
    slug_a = _unique_catalog_slug(code_a, set())
    slug_b = _unique_catalog_slug(code_b, {slug_a})
    assert slug_a != slug_b and slug_b.startswith(slug_a + "-")


def test_postgres_copy_staging_merge_is_idempotent_and_preserves_values():
    source_hash = hashlib.sha256(b"isolated-copy-integration-test").hexdigest()
    batch = [normalize_row(_row("10001", 2, "0.10"), source_hash, 2)]
    try:
        with ShopSession() as db:
            _copy_transaction_batch(db, batch)
            db.commit()
            _copy_transaction_batch(db, batch)
            db.commit()
            rows = db.scalars(select(RetailTransaction).where(RetailTransaction.source_sha256 == source_hash)).all()
            assert len(rows) == 1
            assert rows[0].amount == Decimal("0.20")
    finally:
        with ShopSession.begin() as db:
            db.execute(delete(RetailTransaction).where(RetailTransaction.source_sha256 == source_hash))

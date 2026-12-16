"""Real PostgreSQL validation-rule checks against the isolated QualityShop DB."""

import hashlib
from decimal import Decimal

from sample_app.database import ShopSession
from sample_app.models import RetailTransaction
from sqlalchemy import delete

from automation.data_quality.checks import RULES, run_quality_checks


def test_expected_quality_rule_catalog_is_complete():
    assert len(RULES) == 25
    assert len({rule[0] for rule in RULES}) == 25


def test_known_good_synthetic_shop_data_is_checked_and_persisted():
    report = run_quality_checks(source_type="SYNTHETIC_FIXTURE")
    assert report["rule_count"] == 25
    assert all(result["records_checked"] >= 0 for result in report["results"])
    assert all(
        result["failed_records"] == 0 for result in report["results"] if not result["rule_id"].startswith("HIST_")
    )


def test_deliberately_invalid_historical_amount_is_detected():
    digest = hashlib.sha256(b"qualityops-dq-invalid-fixture").hexdigest()
    with ShopSession.begin() as db:
        db.add(
            RetailTransaction(
                source_sha256=digest,
                source_row=2,
                invoice_no="T123",
                stock_code="S1",
                description="synthetic invalid fixture",
                quantity=2,
                unit_price=Decimal("10.00"),
                amount=Decimal("99.00"),
                row_classification="SALE",
            )
        )
    try:
        report = run_quality_checks(source_type="SYNTHETIC_FIXTURE")
        rule = next(row for row in report["results"] if row["rule_id"] == "HIST_AMOUNT_RECON")
        assert rule["failed_records"] == 1
        assert rule["sample_evidence"] and "record_id" in rule["sample_evidence"][0]
    finally:
        with ShopSession.begin() as db:
            db.execute(delete(RetailTransaction).where(RetailTransaction.source_sha256 == digest))

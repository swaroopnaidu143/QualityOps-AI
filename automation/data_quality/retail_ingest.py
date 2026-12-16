"""Reproducible, bounded-memory UCI Online Retail workbook ingestion."""

import argparse
import hashlib
import json
import re
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from sample_app.database import ShopSession
from sample_app.models import (
    Product,
    RetailIngestBatch,
    RetailTransaction,
    SyntheticRetailIngestBatch,
    SyntheticRetailTransaction,
)
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

EXPECTED = ("InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate", "UnitPrice", "CustomerID", "Country")
DEFAULT_SOURCE = Path(r"C:\Users\swaro\QualityOpsAI-Datasets\raw\online_retail\Online Retail.xlsx")
INGEST_COLUMNS = (
    "id",
    "source_sha256",
    "source_row",
    "invoice_no",
    "stock_code",
    "description",
    "quantity",
    "invoice_date",
    "invoice_date_original",
    "unit_price",
    "customer_id",
    "country",
    "amount",
    "row_classification",
)


def _copy_transaction_batch(db, batch: list[dict]) -> None:
    """COPY one normalized batch into a connection-local staging table, then merge set-wise."""
    db.execute(
        __import__("sqlalchemy").text(
            "CREATE TEMP TABLE IF NOT EXISTS qualityops_retail_stage ("
            "id uuid, source_sha256 varchar(64), source_row integer, invoice_no varchar(32), "
            "stock_code varchar(40), description text, quantity integer, invoice_date timestamptz, "
            "invoice_date_original varchar(80), unit_price numeric(12,4), customer_id varchar(32), "
            "country varchar(120), amount numeric(16,4), row_classification varchar(32)) ON COMMIT PRESERVE ROWS"
        )
    )
    db.execute(__import__("sqlalchemy").text("TRUNCATE qualityops_retail_stage"))
    sa_connection = db.connection()
    driver_connection = sa_connection.connection.driver_connection
    copy_sql = "COPY qualityops_retail_stage (" + ", ".join(INGEST_COLUMNS) + ") FROM STDIN"
    with driver_connection.cursor().copy(copy_sql) as copy:
        for record in batch:
            copy.write_row((uuid.uuid4(), *(record[column] for column in INGEST_COLUMNS[1:])))
    merge_sql = (
        "INSERT INTO retail_transactions (" + ", ".join(INGEST_COLUMNS) + ") "
        "SELECT " + ", ".join(INGEST_COLUMNS) + " FROM qualityops_retail_stage "
        "ON CONFLICT ON CONSTRAINT uq_retail_source_row DO NOTHING"
    )
    db.execute(__import__("sqlalchemy").text(merge_sql))


def _text(value):
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    result = str(value).strip()
    return result or None


def _decimal(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def normalize_row(row: dict, source_hash: str, row_number: int) -> dict:
    quantity_raw = row.get("Quantity")
    quantity = None
    try:
        if (
            quantity_raw is not None
            and not pd.isna(quantity_raw)
            and Decimal(str(quantity_raw)) == Decimal(str(quantity_raw)).to_integral_value()
        ):
            quantity = int(quantity_raw)
    except (InvalidOperation, ValueError, TypeError):
        pass
    price = _decimal(row.get("UnitPrice"))
    invoice_raw = row.get("InvoiceDate")
    dt = None
    if invoice_raw is not None and not (isinstance(invoice_raw, float) and pd.isna(invoice_raw)):
        try:
            parsed = pd.to_datetime(invoice_raw, errors="raise").to_pydatetime()
            dt = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        except (ValueError, TypeError, OverflowError):
            dt = None
    invoice = _text(row.get("InvoiceNo"))
    if quantity is None or price is None or dt is None:
        classification = "INVALID_VALUE"
    elif invoice and invoice.upper().startswith("C"):
        classification = "CANCELLATION"
    elif quantity < 0:
        classification = "RETURN"
    elif quantity == 0 or price < 0:
        classification = "INVALID_VALUE"
    else:
        classification = "SALE"
    amount = (price * quantity) if (price is not None and quantity is not None) else None
    customer = row.get("CustomerID")
    if isinstance(customer, int | float) and not pd.isna(customer) and float(customer).is_integer():
        customer = str(int(customer))
    original_date = (
        None if invoice_raw is None or (isinstance(invoice_raw, float) and pd.isna(invoice_raw)) else str(invoice_raw)
    )
    return {
        "source_sha256": source_hash,
        "source_row": row_number,
        "invoice_no": invoice,
        "stock_code": _text(row.get("StockCode")),
        "description": _text(row.get("Description")),
        "quantity": quantity,
        "invoice_date": dt,
        "invoice_date_original": original_date,
        "unit_price": price,
        "customer_id": _text(customer),
        "country": _text(row.get("Country")),
        "amount": amount,
        "row_classification": classification,
    }


def _stable_slug(code: str) -> str:
    token = re.sub(r"[^a-z0-9]+", "-", code.lower()).strip("-")[:48]
    return f"uci-{token or hashlib.sha1(code.encode()).hexdigest()[:12]}"


def import_workbook(path: Path = DEFAULT_SOURCE, batch_size: int = 3000) -> dict:
    started = time.perf_counter()
    path = path.resolve(strict=True)
    if path.name.lower() != "online retail.xlsx":
        raise ValueError("Only the controlled Online Retail.xlsx input is accepted")
    digest = hashlib.sha256()
    with path.open("rb") as source_stream:
        for block in iter(lambda: source_stream.read(1024 * 1024), b""):
            digest.update(block)
    source_hash = digest.hexdigest()
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    header = tuple(str(value).strip() if value is not None else "" for value in next(rows))
    if header != EXPECTED:
        raise ValueError("Online Retail source schema does not match the documented eight columns")
    stats = {
        "source": path.name,
        "source_sha256": source_hash,
        "original_rows": 0,
        "processed_rows": 0,
        "missing_values": {key: 0 for key in EXPECTED},
        "classification_counts": {},
        "invalid_quantities": 0,
        "invalid_prices": 0,
        "invalid_timestamps": 0,
        "duplicate_candidate_groups": None,
        "duplicate_candidate_rows": None,
        "already_imported": False,
    }
    with ShopSession() as db:
        existing = db.scalar(select(RetailIngestBatch).where(RetailIngestBatch.source_sha256 == source_hash))
        stats["already_imported"] = bool(existing)
        if existing:
            stats["original_rows"] = existing.original_rows
            stats["processed_rows"] = (
                db.scalar(
                    select(func.count())
                    .select_from(RetailTransaction)
                    .where(RetailTransaction.source_sha256 == source_hash)
                )
                or 0
            )
            stats["row_reconciliation_passed"] = stats["original_rows"] == stats["processed_rows"]
            stats["classification_counts"] = dict(
                db.execute(
                    __import__("sqlalchemy").text(
                        "SELECT row_classification, count(*) FROM retail_transactions WHERE source_sha256=:h GROUP BY row_classification"
                    ),
                    {"h": source_hash},
                ).all()
            )
            missing_conditions = {
                "InvoiceNo": "invoice_no IS NULL OR btrim(invoice_no) = ''",
                "StockCode": "stock_code IS NULL OR btrim(stock_code) = ''",
                "Description": "description IS NULL OR btrim(description) = ''",
                "Quantity": "quantity IS NULL",
                "InvoiceDate": "invoice_date IS NULL",
                "UnitPrice": "unit_price IS NULL",
                "CustomerID": "customer_id IS NULL OR btrim(customer_id) = ''",
                "Country": "country IS NULL OR btrim(country) = ''",
            }
            for column, clause in missing_conditions.items():
                stats["missing_values"][column] = db.execute(
                    __import__("sqlalchemy").text(
                        f"SELECT count(*) FROM retail_transactions WHERE source_sha256=:h AND ({clause})"
                    ),
                    {"h": source_hash},
                ).scalar_one()
            stats["invalid_quantities"] = db.execute(
                __import__("sqlalchemy").text(
                    "SELECT count(*) FROM retail_transactions WHERE source_sha256=:h AND (quantity IS NULL OR quantity=0)"
                ),
                {"h": source_hash},
            ).scalar_one()
            stats["invalid_prices"] = db.execute(
                __import__("sqlalchemy").text(
                    "SELECT count(*) FROM retail_transactions WHERE source_sha256=:h AND (unit_price IS NULL OR unit_price < 0)"
                ),
                {"h": source_hash},
            ).scalar_one()
            stats["invalid_timestamps"] = db.execute(
                __import__("sqlalchemy").text(
                    "SELECT count(*) FROM retail_transactions WHERE source_sha256=:h AND invoice_date IS NULL"
                ),
                {"h": source_hash},
            ).scalar_one()
            duplicate_summary = db.execute(
                __import__("sqlalchemy").text(
                    "SELECT count(*) groups, coalesce(sum(n-1),0) duplicate_rows FROM (SELECT count(*) n FROM retail_transactions WHERE source_sha256=:h GROUP BY invoice_no, stock_code, quantity, unit_price, invoice_date, customer_id HAVING count(*) > 1) d"
                ),
                {"h": source_hash},
            ).one()
            stats["duplicate_candidate_groups"], stats["duplicate_candidate_rows"] = duplicate_summary
            stats["catalog_products_added"] = _seed_catalog(db, source_hash)
            stats["ingestion_duration_ms"] = None
            stats["duration_scope"] = (
                "measured idempotent database reconciliation; initial write elapsed time was not captured"
            )
            stats["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
            wb.close()
            return stats
    batch = []
    source_row = 1
    with ShopSession() as db:
        try:
            for values in rows:
                source_row += 1
                raw = dict(zip(EXPECTED, values, strict=True))
                stats["original_rows"] += 1
                for column, value in raw.items():
                    if (
                        value is None
                        or (isinstance(value, float) and pd.isna(value))
                        or (isinstance(value, str) and not value.strip())
                    ):
                        stats["missing_values"][column] += 1
                normalized = normalize_row(raw, source_hash, source_row)
                stats["classification_counts"][normalized["row_classification"]] = (
                    stats["classification_counts"].get(normalized["row_classification"], 0) + 1
                )
                if normalized["quantity"] is None or normalized["quantity"] == 0:
                    stats["invalid_quantities"] += 1
                if normalized["unit_price"] is None or normalized["unit_price"] < 0:
                    stats["invalid_prices"] += 1
                if normalized["invoice_date"] is None:
                    stats["invalid_timestamps"] += 1
                batch.append(normalized)
                if len(batch) >= batch_size:
                    _copy_transaction_batch(db, batch)
                    db.commit()
                    batch.clear()
            if batch:
                _copy_transaction_batch(db, batch)
                db.commit()
            stats["processed_rows"] = (
                db.scalar(
                    select(func.count())
                    .select_from(RetailTransaction)
                    .where(RetailTransaction.source_sha256 == source_hash)
                )
                or 0
            )
            if not existing:
                db.add(
                    RetailIngestBatch(
                        source_sha256=source_hash,
                        source_name=path.name,
                        original_rows=stats["original_rows"],
                        processed_rows=stats["processed_rows"],
                    )
                )
                db.commit()
            dup = db.execute(
                __import__("sqlalchemy").text(
                    "SELECT count(*) AS groups, coalesce(sum(n - 1),0) AS duplicate_rows FROM (SELECT count(*) n FROM retail_transactions WHERE source_sha256=:h GROUP BY invoice_no, stock_code, quantity, unit_price, invoice_date, customer_id HAVING count(*) > 1) d"
                ),
                {"h": source_hash},
            ).one()
            stats["duplicate_candidate_groups"], stats["duplicate_candidate_rows"] = dup
            stats["catalog_products_added"] = _seed_catalog(db, source_hash)
        except Exception:
            db.rollback()
            raise
        finally:
            wb.close()
    stats["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
    stats["ingestion_duration_ms"] = stats["duration_ms"]
    stats["duration_scope"] = "complete workbook processing and idempotent batch reconciliation"
    return stats


def verify_copy_sample(path: Path = DEFAULT_SOURCE, sample_rows: int = 5000, batch_size: int = 1000) -> dict:
    """Exercise COPY and conflict-safe merge against a bounded source sample, then roll back."""
    if not 1 <= sample_rows <= 5000:
        raise ValueError("COPY verification is limited to 5,000 representative rows")
    started = time.perf_counter()
    path = path.resolve(strict=True)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    source_hash = digest.hexdigest()
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.active.iter_rows(values_only=True)
        header = tuple(str(value).strip() if value is not None else "" for value in next(rows))
        if header != EXPECTED:
            raise ValueError("Online Retail source schema does not match the documented eight columns")
        normalized = []
        for row_number, values in enumerate(rows, start=2):
            normalized.append(normalize_row(dict(zip(EXPECTED, values, strict=True)), source_hash, row_number))
            if len(normalized) == sample_rows:
                break
        if len(normalized) != sample_rows:
            raise ValueError(f"Workbook contains only {len(normalized)} source rows; expected {sample_rows}")
        with ShopSession() as db:
            try:
                for offset in range(0, len(normalized), batch_size):
                    _copy_transaction_batch(db, normalized[offset : offset + batch_size])
                stored = (
                    db.execute(
                        __import__("sqlalchemy").text(
                            "SELECT source_row, invoice_no, stock_code, quantity, invoice_date_original, unit_price, "
                            "customer_id, country, amount, row_classification FROM retail_transactions "
                            "WHERE source_sha256=:h AND source_row BETWEEN 2 AND :last ORDER BY source_row"
                        ),
                        {"h": source_hash, "last": sample_rows + 1},
                    )
                    .mappings()
                    .all()
                )
                expected = [
                    tuple(
                        row[key]
                        for key in (
                            "source_row",
                            "invoice_no",
                            "stock_code",
                            "quantity",
                            "invoice_date_original",
                            "unit_price",
                            "customer_id",
                            "country",
                            "amount",
                            "row_classification",
                        )
                    )
                    for row in normalized
                ]
                actual = [tuple(row.values()) for row in stored]
                if len(stored) != sample_rows or actual != expected:
                    raise RuntimeError("COPY sample reconciliation did not match stored source rows")
            finally:
                db.rollback()
    finally:
        workbook.close()
    return {
        "source": path.name,
        "source_sha256": source_hash,
        "sample_rows": sample_rows,
        "copy_batch_size": batch_size,
        "validated_rows": sample_rows,
        "transaction_rolled_back": True,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
    }


def import_synthetic_fixture() -> dict:
    """Seed documented deterministic examples when the external workbook is unavailable."""
    fixture = [
        ["10001", "A100", "Fixture mug", 2, "2010-12-01 08:26:00", "4.25", "12345", "United Kingdom"],
        ["10001", "A101", "Fixture tote", 1, "2010-12-01 08:26:00", "8.00", "12345", "United Kingdom"],
        ["C10002", "A100", "Fixture mug", -1, "2010-12-01 09:10:00", "4.25", "12345", "United Kingdom"],
        ["10003", "A102", "Fixture bottle", -1, "2010-12-01 09:30:00", "9.00", None, "France"],
        ["10004", "A103", "Fixture notebook", 3, "2010-12-02 10:00:00", "2.10", "23456", "Germany"],
        ["10004", "A103", "Fixture notebook", 3, "2010-12-02 10:00:00", "2.10", "23456", "Germany"],
        ["10005", "A104", "Fixture lamp", 0, "2010-12-02 11:00:00", "12.00", "34567", "Spain"],
        ["10006", "A105", "Fixture cable", 1, "invalid-date", "3.50", None, "Italy"],
        ["10007", "A106", "Fixture socks", 2, "2010-12-03 12:00:00", "-1.00", "45678", "France"],
        ["10008", None, "Missing identifier example", 1, "2010-12-03 13:00:00", "5.00", None, "Belgium"],
        [None, "A107", "Missing invoice example", 1, "2010-12-04 14:00:00", "6.00", "56789", "Portugal"],
        [
            "10009",
            "A108",
            "Invalid numeric example",
            "not-an-integer",
            "2010-12-04 15:00:00",
            "unknown",
            None,
            "Sweden",
        ],
    ]
    serialized = json.dumps(fixture, separators=(",", ":"), ensure_ascii=False)
    source_hash = hashlib.sha256(serialized.encode()).hexdigest()
    with ShopSession.begin() as db:
        if db.scalar(
            select(SyntheticRetailIngestBatch.id).where(SyntheticRetailIngestBatch.source_sha256 == source_hash)
        ):
            processed = (
                db.scalar(
                    select(func.count())
                    .select_from(SyntheticRetailTransaction)
                    .where(SyntheticRetailTransaction.source_sha256 == source_hash)
                )
                or 0
            )
            return {
                "source": "deterministic synthetic fixture",
                "source_sha256": source_hash,
                "original_rows": len(fixture),
                "processed_rows": processed,
                "already_imported": True,
                "real_dataset": False,
            }
        records = [
            normalize_row(dict(zip(EXPECTED, row, strict=True)), source_hash, index + 2)
            for index, row in enumerate(fixture)
        ]
        db.execute(
            insert(SyntheticRetailTransaction)
            .values(records)
            .on_conflict_do_nothing(constraint="uq_synthetic_retail_source_row")
        )
        db.add(
            SyntheticRetailIngestBatch(
                source_sha256=source_hash,
                source_name="synthetic-online-retail-fixture",
                original_rows=len(fixture),
                processed_rows=len(records),
            )
        )
    return {
        "source": "deterministic synthetic fixture",
        "source_sha256": source_hash,
        "original_rows": len(fixture),
        "processed_rows": len(fixture),
        "already_imported": False,
        "real_dataset": False,
        "note": "This is synthetic QA data, not UCI dataset content.",
    }


def _unique_catalog_slug(stock_code: str, existing_slugs: set[str]) -> str:
    base = _stable_slug(stock_code)
    if base not in existing_slugs:
        return base
    suffix = hashlib.sha1(stock_code.encode()).hexdigest()[:8]
    candidate = f"{base}-{suffix}"
    counter = 1
    while candidate in existing_slugs:
        candidate = f"{base}-{suffix}-{counter}"
        counter += 1
    return candidate


def _seed_catalog(db, source_hash: str, limit: int = 100, max_source_row: int | None = None) -> int:
    row_filter = "AND source_row <= :row_limit " if max_source_row is not None else ""
    parameters = {"h": source_hash, "n": limit}
    if max_source_row is not None:
        parameters["row_limit"] = max_source_row
    records = db.execute(
        __import__("sqlalchemy").text(
            "SELECT stock_code, max(description) description, percentile_cont(0.5) WITHIN GROUP (ORDER BY unit_price) median_price "
            "FROM retail_transactions WHERE source_sha256=:h "
            + row_filter
            + "AND stock_code IS NOT NULL AND description IS NOT NULL AND unit_price > 0 "
            "GROUP BY stock_code ORDER BY stock_code LIMIT :n"
        ),
        parameters,
    ).mappings()
    count = 0
    existing_skus = set(db.scalars(select(Product.sku)))
    existing_slugs = set(db.scalars(select(Product.slug)))
    for row in records:
        sku = f"UCI-{row['stock_code']}"[:40]
        if sku in existing_skus:
            continue
        name = row["description"].strip()[:160]
        if not name:
            continue
        slug = _unique_catalog_slug(row["stock_code"], existing_slugs)
        db.add(
            Product(
                sku=sku,
                slug=slug,
                name=name,
                category="UCI Online Retail",
                description=name,
                price=Decimal(str(row["median_price"])).quantize(Decimal("0.01")),
                inventory=10,
                catalog_source="UCI Online Retail; deterministic stock-code order",
                inventory_source="synthetic generated; not historical",
            )
        )
        existing_skus.add(sku)
        existing_slugs.add(slug)
        count += 1
    db.commit()
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", nargs="?", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--batch-size", type=int, default=3000)
    parser.add_argument("--synthetic-fixture", action="store_true")
    parser.add_argument("--verify-copy-sample", type=int, metavar="ROWS")
    args = parser.parse_args()
    if args.synthetic_fixture:
        result = import_synthetic_fixture()
    elif args.verify_copy_sample is not None:
        result = verify_copy_sample(args.source, args.verify_copy_sample, min(args.batch_size, 1000))
    else:
        result = import_workbook(args.source, args.batch_size)
    report = Path(__file__).resolve().parents[2] / "reports" / "data-quality"
    report.mkdir(parents=True, exist_ok=True)
    target = report / f"retail-ingest-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    target.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(
        f"Dataset report written to {target}; rows validated: {result.get('processed_rows', result.get('validated_rows', 0))}"
    )


if __name__ == "__main__":
    main()

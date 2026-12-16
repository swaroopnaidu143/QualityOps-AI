"""Fixed, parameterized SQL data quality checks; no user SQL is accepted."""

import json
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sample_app.database import ShopSession
from sample_app.models import DataQualityCheck, DataQualityRun
from sqlalchemy import text

RULES = [
    (
        "HIST_REQUIRED_INVOICE",
        "Historical invoice number present",
        "WARN",
        "retail_transactions",
        "invoice_no IS NULL OR btrim(invoice_no) = ''",
    ),
    (
        "HIST_REQUIRED_PRODUCT",
        "Historical stock code present",
        "WARN",
        "retail_transactions",
        "stock_code IS NULL OR btrim(stock_code) = ''",
    ),
    (
        "HIST_DUPLICATE_CANDIDATE",
        "Historical duplicate transaction candidates",
        "WARN",
        "retail_transactions",
        "EXISTS (SELECT 1 FROM retail_transactions d WHERE d.source_sha256 = retail_transactions.source_sha256 AND d.id <> retail_transactions.id AND d.invoice_no IS NOT DISTINCT FROM retail_transactions.invoice_no AND d.stock_code IS NOT DISTINCT FROM retail_transactions.stock_code AND d.quantity IS NOT DISTINCT FROM retail_transactions.quantity AND d.unit_price IS NOT DISTINCT FROM retail_transactions.unit_price AND d.invoice_date IS NOT DISTINCT FROM retail_transactions.invoice_date AND d.customer_id IS NOT DISTINCT FROM retail_transactions.customer_id)",
    ),
    (
        "HIST_INVOICE_FORMAT",
        "Historical invoice identifier format",
        "WARN",
        "retail_transactions",
        "invoice_no IS NOT NULL AND invoice_no !~ '^[A-Za-z0-9-]+$'",
    ),
    (
        "HIST_PRODUCT_FORMAT",
        "Historical product identifier format",
        "WARN",
        "retail_transactions",
        "stock_code IS NOT NULL AND stock_code !~ '^[A-Za-z0-9._-]+$'",
    ),
    ("HIST_ZERO_QUANTITY", "Historical zero quantity review", "WARN", "retail_transactions", "quantity = 0"),
    (
        "HIST_NEGATIVE_QUANTITY_CLASS",
        "Historical returns classified",
        "WARN",
        "retail_transactions",
        "quantity < 0 AND row_classification NOT IN ('RETURN', 'CANCELLATION')",
    ),
    ("HIST_NEGATIVE_PRICE", "Historical unit price nonnegative", "ERROR", "retail_transactions", "unit_price < 0"),
    (
        "HIST_MISSING_DATE",
        "Historical invoice timestamp present",
        "WARN",
        "retail_transactions",
        "invoice_date IS NULL",
    ),
    (
        "HIST_MISSING_CUSTOMER_ID",
        "Historical customer identifier present",
        "WARN",
        "retail_transactions",
        "customer_id IS NULL OR btrim(customer_id) = ''",
    ),
    (
        "HIST_AMOUNT_RECON",
        "Historical decimal amount reconciliation",
        "ERROR",
        "retail_transactions",
        "amount IS NOT NULL AND quantity IS NOT NULL AND unit_price IS NOT NULL AND amount <> quantity * unit_price",
    ),
    ("HIST_SOURCE_ROW_UNIQUE", "Source rows unique per import", "ERROR", "retail_transactions", "false"),
    ("PRODUCT_PRICE_NONNEG", "Product prices nonnegative", "ERROR", "shop_products", "price < 0"),
    ("PRODUCT_INVENTORY_NONNEG", "Synthetic inventory nonnegative", "ERROR", "shop_products", "inventory < 0"),
    (
        "CART_QUANTITY_RANGE",
        "Cart quantity in supported range",
        "ERROR",
        "shop_cart_items",
        "quantity NOT BETWEEN 1 AND 20",
    ),
    (
        "CART_PRODUCT_PRESENT",
        "Cart product reference present",
        "ERROR",
        "shop_cart_items",
        "NOT EXISTS (SELECT 1 FROM shop_products p WHERE p.id = shop_cart_items.product_id)",
    ),
    (
        "ORDER_CUSTOMER_PRESENT",
        "Order customer reference present",
        "ERROR",
        "shop_orders",
        "NOT EXISTS (SELECT 1 FROM shop_users u WHERE u.id = shop_orders.user_id)",
    ),
    (
        "ORDER_ITEM_PRESENT",
        "Order has at least one item",
        "WARN",
        "shop_orders",
        "NOT EXISTS (SELECT 1 FROM shop_order_items i WHERE i.order_id = shop_orders.id) AND status <> 'CANCELLED'",
    ),
    (
        "ORDER_SUBTOTAL_RECON",
        "Order subtotal matches item snapshots",
        "ERROR",
        "shop_orders",
        "abs(subtotal - coalesce((SELECT sum(i.unit_price * i.quantity) FROM shop_order_items i WHERE i.order_id = shop_orders.id), 0)) > 0.01",
    ),
    ("ORDER_DISCOUNT_RANGE", "Order discount does not exceed subtotal", "ERROR", "shop_orders", "discount > subtotal"),
    (
        "ORDER_TOTAL_RECON",
        "Order total equals subtotal less discount",
        "ERROR",
        "shop_orders",
        "abs(total - greatest(0, subtotal - discount)) > 0.01",
    ),
    ("ORDER_STATUS_VALID", "Order status is valid", "ERROR", "shop_orders", "status NOT IN ('PLACED', 'CANCELLED')"),
    (
        "PAYMENT_ORDER_LINK",
        "Placed order has simulated payment",
        "ERROR",
        "shop_orders",
        "status = 'PLACED' AND NOT EXISTS (SELECT 1 FROM shop_simulated_payments p WHERE p.order_id = shop_orders.id AND p.simulated = true)",
    ),
    (
        "PAYMENT_STATUS_VALID",
        "Simulated payment state is valid",
        "ERROR",
        "shop_simulated_payments",
        "status NOT IN ('SIMULATED_APPROVED', 'SIMULATED_DECLINED', 'SIMULATED_REFUNDED') OR simulated IS NOT TRUE",
    ),
    (
        "BATCH_ROW_RECON",
        "Imported source rows reconcile to batch",
        "ERROR",
        "retail_ingest_batches",
        "processed_rows <> (SELECT count(*) FROM retail_transactions t WHERE t.source_sha256 = retail_ingest_batches.source_sha256)",
    ),
]


def _scalar(db, query: str, **params) -> int:
    return int(db.execute(text(query), params).scalar_one())


def run_quality_checks(source_type: str = "OPERATIONAL", persist: bool = True) -> dict:
    started = time.perf_counter()
    results = []
    with ShopSession() as db:
        if not persist:
            db.execute(text("SET TRANSACTION READ ONLY"))
        for rule_id, name, severity, table, failure_clause in RULES:
            t0 = time.perf_counter()
            checked = _scalar(db, f"SELECT count(*) FROM {table}")
            if rule_id == "HIST_DUPLICATE_CANDIDATE":
                failed = _scalar(
                    db,
                    "SELECT coalesce(sum(n - 1), 0) FROM (SELECT count(*) n FROM retail_transactions GROUP BY source_sha256, invoice_no, stock_code, quantity, unit_price, invoice_date, customer_id HAVING count(*) > 1) duplicate_groups",
                )
            else:
                failed = _scalar(db, f"SELECT count(*) FROM {table} WHERE {failure_clause}")
            samples = []
            if failed:
                if rule_id == "HIST_DUPLICATE_CANDIDATE":
                    samples = (
                        db.execute(
                            text(
                                "SELECT min(id::text) FROM retail_transactions GROUP BY source_sha256, invoice_no, stock_code, quantity, unit_price, invoice_date, customer_id HAVING count(*) > 1 LIMIT 5"
                            )
                        )
                        .scalars()
                        .all()
                    )
                else:
                    samples = (
                        db.execute(text(f"SELECT id::text FROM {table} WHERE {failure_clause} LIMIT 5")).scalars().all()
                    )
            ms = round((time.perf_counter() - t0) * 1000, 3)
            results.append(
                {
                    "rule_id": rule_id,
                    "rule_name": name,
                    "severity": severity,
                    "records_checked": checked,
                    "failed_records": failed,
                    "passed_records": checked - failed,
                    "failure_percent": round((failed / checked * 100) if checked else 0.0, 3),
                    "sample_evidence": [{"record_id": s} for s in samples],
                    "duration_ms": ms,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )
        total_ms = round((time.perf_counter() - started) * 1000, 3)
        run_id = uuid.uuid4()
        if persist:
            checked_total = sum(r["records_checked"] for r in results)
            db.add(
                DataQualityRun(
                    id=run_id, source_type=source_type, records_checked=checked_total, duration_ms=int(total_ms)
                )
            )
            db.flush()
            for row in results:
                db.add(
                    DataQualityCheck(
                        run_id=run_id,
                        rule_id=row["rule_id"],
                        rule_name=row["rule_name"],
                        severity=row["severity"],
                        records_checked=row["records_checked"],
                        failed_records=row["failed_records"],
                        passed_records=row["passed_records"],
                        failure_percent=Decimal(str(row["failure_percent"])),
                        sample_evidence=json.dumps(row["sample_evidence"]),
                        duration_ms=int(row["duration_ms"]),
                    )
                )
            db.commit()
    return {
        "run_id": str(run_id),
        "source_type": source_type,
        "rule_count": len(results),
        "duration_ms": total_ms,
        "results": results,
    }

"""Run a controlled coupon defect and corrected checkout in test-only app mode."""

import json
import secrets
import time
import uuid
from datetime import datetime
from decimal import Decimal
from html import escape
from pathlib import Path

from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sample_app.config import get_settings
from sample_app.database import ShopSession
from sample_app.main import create_app
from sample_app.models import CartItem, Product, ShopCart, ShopOrder, ShopOrderItem, ShopUser, SimulatedPayment
from sample_app.models import ShopSession as ShopLoginSession
from sqlalchemy import delete, select

ROOT = Path(__file__).resolve().parents[2]


def _checkout(defect: bool) -> Decimal:
    user_id = uuid.uuid4()
    product_id = uuid.uuid4()
    suffix = uuid.uuid4().hex[:12]
    email = f"defect-{suffix}@example.com"
    password = secrets.token_urlsafe(24)
    with ShopSession.begin() as db:
        db.add(
            ShopUser(
                id=user_id,
                email=email,
                full_name="Isolated defect fixture",
                password_hash=PasswordHasher().hash(password),
            )
        )
        db.add(
            Product(
                id=product_id,
                sku=f"DEF-{suffix}",
                slug=f"defect-{suffix}",
                name="Defect fixture product",
                description="Temporary test-only fixed-price fixture",
                category="Test fixture",
                price=Decimal("500.00"),
                inventory=5,
                catalog_source="synthetic defect fixture",
                inventory_source="synthetic",
            )
        )
    settings = get_settings().model_copy(update={"environment": "test", "defect_demo": defect})
    try:
        with TestClient(create_app(settings)) as client:
            login = client.post("/api/auth/login", json={"email": email, "password": password})
            if login.status_code != 200:
                raise RuntimeError("isolated demo login failed")
            added = client.post("/api/cart/items", json={"product_id": str(product_id), "quantity": 2})
            if added.status_code != 201:
                raise RuntimeError("isolated demo cart setup failed")
            coupon = client.post("/api/cart/coupon", json={"code": "DEMO20"})
            if coupon.status_code != 200:
                raise RuntimeError("isolated demo coupon setup failed")
            order = client.post("/api/checkout", json={"payment_method": "SIMULATED"})
            if order.status_code != 201:
                raise RuntimeError("isolated simulated checkout failed")
            return Decimal(order.json()["total"])
    finally:
        with ShopSession.begin() as db:
            cart_ids = select(ShopCart.id).where(ShopCart.user_id == user_id)
            order_ids = select(ShopOrder.id).where(ShopOrder.user_id == user_id)
            db.execute(delete(CartItem).where(CartItem.cart_id.in_(cart_ids)))
            db.execute(delete(ShopCart).where(ShopCart.user_id == user_id))
            db.execute(delete(ShopOrderItem).where(ShopOrderItem.order_id.in_(order_ids)))
            db.execute(delete(SimulatedPayment).where(SimulatedPayment.order_id.in_(order_ids)))
            db.execute(delete(ShopOrder).where(ShopOrder.user_id == user_id))
            db.execute(delete(ShopLoginSession).where(ShopLoginSession.user_id == user_id))
            db.execute(delete(ShopUser).where(ShopUser.id == user_id))
            db.execute(delete(Product).where(Product.id == product_id))


def run_demo() -> dict:
    started = time.perf_counter()
    expected = Decimal("800.00")
    defective_actual = _checkout(True)
    corrected_actual = _checkout(False)
    report = {
        "engine": "REGRESSION",
        "mode": "isolated_test_only",
        "scenario": "subtotal 1000.00 with 20 percent coupon",
        "expected_total": str(expected),
        "intentional_defect": {
            "observed_total": str(defective_actual),
            "detected": defective_actual != expected,
            "classification": "FAILURE_DETECTED" if defective_actual != expected else "UNEXPECTED_PASS",
        },
        "corrected_implementation": {"observed_total": str(corrected_actual), "passed": corrected_actual == expected},
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "real_payment": False,
    }
    folder = ROOT / "reports" / "regression"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"defect-demo-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    (folder / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    html = f"<!doctype html><meta charset='utf-8'><title>Controlled defect demo</title><h1>Controlled coupon defect demonstration</h1><p>Expected: {escape(str(expected))}</p><p>Defect observed: {escape(str(defective_actual))}; detected: {defective_actual != expected}</p><p>Correct implementation: {escape(str(corrected_actual))}; passed: {corrected_actual == expected}</p><p>Duration: {report['duration_ms']} ms</p>"
    (folder / f"{stem}.html").write_text(html, encoding="utf-8")
    return report


def main() -> None:
    report = run_demo()
    print(
        f"Defect detected={report['intentional_defect']['detected']}; corrected pass={report['corrected_implementation']['passed']}; expected={report['expected_total']}; observed={report['intentional_defect']['observed_total']} vs {report['corrected_implementation']['observed_total']}"
    )
    if not report["intentional_defect"]["detected"] or not report["corrected_implementation"]["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

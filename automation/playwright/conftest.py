"""One-browser isolated contexts and credential-free failure evidence."""

import json
import os
import uuid
import zipfile
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright
from sample_app.database import ShopSession
from sample_app.models import CartItem, Product, ShopCart, ShopOrder, ShopOrderItem, ShopUser, SimulatedPayment
from sqlalchemy import delete, select

from automation.target import TARGET as BASE_URL

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = Path(os.environ["QUALITYOPS_CASE_EVIDENCE"]) if "QUALITYOPS_CASE_EVIDENCE" in os.environ else None
CREDS = json.loads((ROOT / "sample_app" / ".credentials").read_text(encoding="utf-8"))["buyer"]
STOCK = {
    "QS-MUG-001": 40,
    "QS-BAG-002": 30,
    "QS-BTL-003": 24,
    "QS-LMP-004": 18,
    "QS-NBK-005": 60,
    "QS-HDP-006": 12,
    "QS-SCK-007": 36,
    "QS-CBL-008": 50,
}


def _sanitize_trace(path: Path, token: str) -> None:
    temporary = path.with_suffix(".sanitized.zip")
    replacements = [
        (CREDS["password"].encode(), b"[REDACTED_PASSWORD]"),
        (token.encode(), b"[REDACTED_SESSION]") if token else None,
        (CREDS["email"].encode(), b"[REDACTED_EMAIL]"),
    ]
    with (
        zipfile.ZipFile(path, "r") as source,
        zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as target,
    ):
        for entry in source.infolist():
            data = source.read(entry.filename)
            for replacement in replacements:
                if replacement:
                    data = data.replace(*replacement)
            target.writestr(entry, data)
    temporary.replace(path)


def _reset():
    with ShopSession.begin() as db:
        user = db.scalar(select(ShopUser).where(ShopUser.email == CREDS["email"].lower()))
        if user:
            cart_ids = select(ShopCart.id).where(ShopCart.user_id == user.id)
            db.execute(delete(CartItem).where(CartItem.cart_id.in_(cart_ids)))
            db.execute(delete(ShopCart).where(ShopCart.user_id == user.id))
            order_ids = select(ShopOrder.id).where(ShopOrder.user_id == user.id)
            db.execute(delete(ShopOrderItem).where(ShopOrderItem.order_id.in_(order_ids)))
            db.execute(delete(SimulatedPayment).where(SimulatedPayment.order_id.in_(order_ids)))
            db.execute(delete(ShopOrder).where(ShopOrder.user_id == user.id))
        for sku, quantity in STOCK.items():
            product = db.scalar(select(Product).where(Product.sku == sku))
            if product:
                product.inventory = quantity


@pytest.fixture
def ui_page(request):
    _reset()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(base_url=BASE_URL, viewport={"width": 1280, "height": 900})
        context.route(
            "**/*", lambda route: route.continue_() if route.request.url.startswith(BASE_URL + "/") else route.abort()
        )
        page = context.new_page()
        page.goto("/")
        yield page
        if getattr(request.node, "rep_call", None) and request.node.rep_call.failed:
            folder = EVIDENCE or ROOT / "artifacts" / "screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"ui-{uuid.uuid4().hex}.png"
            page.evaluate(
                """() => { for (const e of document.querySelectorAll('input[type=email],input[type=password]')) { e.value=''; e.setAttribute('value',''); } }"""
            )
            page.screenshot(path=str(path), full_page=True)
            request.node.user_properties.append(("evidence", path.name if EVIDENCE else str(path.relative_to(ROOT))))
        context.close()
        browser.close()


@pytest.fixture
def shop_page(request):
    _reset()
    with httpx.Client(base_url=BASE_URL, timeout=8) as client:
        response = client.post("/api/auth/login", json=CREDS)
        assert response.status_code == 200, "seeded QualityShop user could not sign in"
        token = client.cookies.get("qualityshop_session")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(base_url=BASE_URL, viewport={"width": 1280, "height": 900})
        context.add_cookies(
            [{"name": "qualityshop_session", "value": token, "url": BASE_URL, "httpOnly": True, "sameSite": "Lax"}]
        )
        context.tracing.start(screenshots=True, snapshots=True, sources=False)
        context.route(
            "**/*", lambda route: route.continue_() if route.request.url.startswith(BASE_URL + "/") else route.abort()
        )
        page = context.new_page()
        page.goto("/")
        page.get_by_test_id("product-list").wait_for(state="visible")
        yield page
        failed = bool(getattr(request.node, "rep_call", None) and request.node.rep_call.failed)
        if failed:
            folder = EVIDENCE or ROOT / "artifacts" / "screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"ui-{uuid.uuid4().hex}.png"
            page.screenshot(path=str(path), full_page=True)
            request.node.user_properties.append(("evidence", path.name if EVIDENCE else str(path.relative_to(ROOT))))
            trace_dir = EVIDENCE or ROOT / "artifacts" / "traces"
            trace_dir.mkdir(parents=True, exist_ok=True)
            trace = trace_dir / f"ui-{uuid.uuid4().hex}.zip"
            context.tracing.stop(path=str(trace))
            _sanitize_trace(trace, token)
            request.node.user_properties.append(("trace", trace.name if EVIDENCE else str(trace.relative_to(ROOT))))
        else:
            context.tracing.stop()
        context.close()
        browser.close()

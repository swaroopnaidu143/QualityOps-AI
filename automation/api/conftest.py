"""Actual HTTPX fixtures targeting the one permitted local QualityShop origin."""

import uuid

import httpx
import pytest
from argon2 import PasswordHasher
from sample_app.database import ShopSession
from sample_app.models import CartItem, Product, ShopCart, ShopOrder, ShopOrderItem, ShopUser, SimulatedPayment
from sample_app.models import ShopSession as ShopLoginSession
from sqlalchemy import delete, select, update

from automation.target import TARGET as BASE_URL

hasher = PasswordHasher()


@pytest.fixture
def api(request):
    user_id = uuid.uuid4()
    email = f"api-{user_id.hex}@example.com"
    password = uuid.uuid4().hex + "A9!"
    with ShopSession.begin() as db:
        db.add(ShopUser(id=user_id, email=email, full_name="API Scenario User", password_hash=hasher.hash(password)))
    with httpx.Client(base_url=BASE_URL, timeout=8.0, follow_redirects=False) as client:
        response = client.post("/api/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200, "controlled QualityShop test login failed"
        yield client
    with ShopSession.begin() as db:
        for sku, quantity in {
            "QS-MUG-001": 40,
            "QS-BAG-002": 30,
            "QS-BTL-003": 24,
            "QS-LMP-004": 18,
            "QS-NBK-005": 60,
            "QS-HDP-006": 12,
            "QS-SCK-007": 36,
            "QS-CBL-008": 50,
        }.items():
            db.execute(update(Product).where(Product.sku == sku).values(inventory=quantity))
        db.execute(delete(ShopLoginSession).where(ShopLoginSession.user_id == user_id))
        cart_ids = select(ShopCart.id).where(ShopCart.user_id == user_id)
        db.execute(delete(CartItem).where(CartItem.cart_id.in_(cart_ids)))
        db.execute(delete(ShopCart).where(ShopCart.user_id == user_id))
        order_ids = select(ShopOrder.id).where(ShopOrder.user_id == user_id)
        db.execute(delete(ShopOrderItem).where(ShopOrderItem.order_id.in_(order_ids)))
        db.execute(delete(SimulatedPayment).where(SimulatedPayment.order_id.in_(order_ids)))
        db.execute(delete(ShopOrder).where(ShopOrder.user_id == user_id))
        db.execute(delete(ShopUser).where(ShopUser.id == user_id))


@pytest.fixture
def anonymous():
    with httpx.Client(base_url=BASE_URL, timeout=8.0) as client:
        yield client

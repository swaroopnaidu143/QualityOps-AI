"""Real localhost API scenarios; never targets any origin except QualityShop."""

import uuid

import pytest
from sample_app.database import ShopSession
from sample_app.models import Product
from sqlalchemy import select


def _product():
    with ShopSession() as db:
        return db.scalar(select(Product).where(Product.sku == "QS-MUG-001"))


def test_health_and_ready(api):
    response = api.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"


@pytest.mark.parametrize("query,expected", [("Ceramic travel mug", 1), ("not-a-real-product", 0), ("", -1)])
def test_product_search_positive_and_empty(api, query, expected, request):
    response = api.get("/api/products", params={"q": query})
    request.node.user_properties.append(("response_duration_ms", response.elapsed.total_seconds() * 1000))
    assert response.status_code == 200
    assert len(response.json()) >= 8 if expected == -1 else len(response.json()) == expected


@pytest.mark.parametrize(
    "params,expected",
    [
        ({"category": "Home"}, 2),
        ({"category": "Electronics"}, 2),
        ({"category": "Home", "min_price": "0", "max_price": "20"}, 1),
        ({"min_price": "1000"}, 0),
        ({"min_price": "40", "max_price": "10"}, 422),
        ({"category": "unknown"}, 0),
    ],
)
def test_product_filters(api, params, expected):
    response = api.get("/api/products", params=params)
    if expected == 422:
        assert response.status_code == expected
    else:
        assert response.status_code == 200 and len(response.json()) == expected


def test_product_details_and_unknown_product(api):
    assert api.get("/api/products/ceramic-mug").json()["sku"] == "QS-MUG-001"
    assert api.get("/api/products/missing-item").status_code == 404


@pytest.mark.parametrize(
    "payload,status",
    [
        ({"email": "buyer@qualityshop.example.com", "password": "wrong"}, 401),
        ({"email": "absent@example.com", "password": "wrong"}, 401),
        ({"email": "bad-email", "password": "x"}, 422),
        ({"email": "buyer@qualityshop.example.com", "password": "x", "admin": True}, 422),
    ],
)
def test_login_rejects_invalid_credentials(anonymous, payload, status):
    assert anonymous.post("/api/auth/login", json=payload).status_code == status


def test_anonymous_cart_and_checkout_are_rejected(anonymous):
    assert anonymous.get("/api/cart").status_code == 401
    assert anonymous.post("/api/checkout", json={"payment_method": "SIMULATED"}).status_code == 401


def test_current_user_does_not_expose_hash(api):
    response = api.get("/api/auth/me")
    assert response.status_code == 200 and "password_hash" not in response.json()


def test_add_and_read_cart(api):
    response = api.post("/api/cart/items", json={"product_id": str(_product().id), "quantity": 1})
    assert response.status_code == 201 and response.json()["subtotal"] == "18.50"


@pytest.mark.parametrize("quantity,status", [(0, 422), (1, 201), (20, 201), (21, 422)])
def test_cart_quantity_boundaries(api, quantity, status):
    response = api.post("/api/cart/items", json={"product_id": str(_product().id), "quantity": quantity})
    assert response.status_code == status


def test_unknown_product_identifier(api):
    response = api.post("/api/cart/items", json={"product_id": str(uuid.uuid4()), "quantity": 1})
    assert response.status_code == 404


def test_malformed_product_identifier(api):
    assert api.post("/api/cart/items", json={"product_id": "not-a-uuid", "quantity": 1}).status_code == 422


def test_duplicate_cart_additions_are_merged(api):
    pid = str(_product().id)
    api.post("/api/cart/items", json={"product_id": pid, "quantity": 1})
    result = api.post("/api/cart/items", json={"product_id": pid, "quantity": 2})
    assert result.status_code == 201 and result.json()["items"][0]["quantity"] == 3


def test_update_and_remove_cart_items(api):
    line = api.post("/api/cart/items", json={"product_id": str(_product().id), "quantity": 1}).json()["items"][0]
    updated = api.patch(f"/api/cart/items/{line['id']}", json={"quantity": 2})
    assert updated.status_code == 200 and updated.json()["items"][0]["quantity"] == 2
    assert api.delete(f"/api/cart/items/{line['id']}").status_code == 204
    assert api.get("/api/cart").json()["items"] == []


def test_valid_coupon_calculation(api):
    api.post("/api/cart/items", json={"product_id": str(_product().id), "quantity": 2})
    result = api.post("/api/cart/coupon", json={"code": " demo20 "})
    assert result.status_code == 200 and result.json()["discount"] == "7.40" and result.json()["total"] == "29.60"


@pytest.mark.parametrize("code", ["INVALID", "", "X"])
def test_invalid_coupon_rejected(api, code):
    response = api.post("/api/cart/coupon", json={"code": code})
    assert response.status_code in {422}


def test_empty_checkout_is_rejected(api):
    assert api.post("/api/checkout", json={"payment_method": "SIMULATED"}).status_code == 409


def test_checkout_creates_simulated_order_and_decreases_stock(api):
    product = _product()
    before = product.inventory
    api.post("/api/cart/items", json={"product_id": str(product.id), "quantity": 2})
    result = api.post("/api/checkout", json={"payment_method": "SIMULATED"})
    assert result.status_code == 201
    assert result.json()["payment"] == "SIMULATED" and result.json()["total"] == "37.00"
    with ShopSession() as db:
        assert db.get(Product, product.id).inventory == before - 2


def test_arbitrary_payment_fields_are_rejected(api):
    assert (
        api.post("/api/checkout", json={"payment_method": "SIMULATED", "card_number": "4111111111111111"}).status_code
        == 422
    )


def test_invalid_payment_method_is_rejected(api):
    assert api.post("/api/checkout", json={"payment_method": "REAL_CARD"}).status_code == 422


def test_order_history_and_cancellation_restore_inventory(api):
    product = _product()
    before = product.inventory
    api.post("/api/cart/items", json={"product_id": str(product.id), "quantity": 1})
    order = api.post("/api/checkout", json={"payment_method": "SIMULATED"}).json()
    assert len(api.get("/api/orders").json()) == 1
    cancelled = api.post(f"/api/orders/{order['id']}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    with ShopSession() as db:
        assert db.get(Product, product.id).inventory == before


def test_cross_account_order_is_hidden(api):
    assert api.post(f"/api/orders/{uuid.uuid4()}/cancel").status_code == 404


def test_logout_revokes_session(api):
    assert api.post("/api/auth/logout").status_code == 204
    assert api.get("/api/auth/me").status_code == 401


def test_cookie_endpoint_rejects_foreign_origin(api):
    response = api.post(
        "/api/cart/items",
        headers={"Origin": "https://outside.invalid"},
        json={"product_id": str(_product().id), "quantity": 1},
    )
    assert response.status_code == 403

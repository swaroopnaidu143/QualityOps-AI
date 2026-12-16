"""Local-only QualityShop commerce app with simulated payment processing."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from sample_app.config import ShopSettings, get_settings
from sample_app.database import get_db
from sample_app.models import (
    CartItem,
    Coupon,
    Product,
    ShopCart,
    ShopOrder,
    ShopOrderItem,
    ShopSession,
    ShopUser,
    SimulatedPayment,
)

COOKIE = "qualityshop_session"
password_hasher = PasswordHasher()
_DUMMY_HASH = password_hasher.hash(secrets.token_urlsafe(32))


class LoginInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class CartItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: uuid.UUID
    quantity: int = Field(ge=1, le=20)


class QuantityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(ge=1, le=20)


class CouponInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=2, max_length=40)

    @field_validator("code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        return value.strip().upper()


class CheckoutInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payment_method: str = Field(pattern="^SIMULATED$")


def _money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _product(product: Product) -> dict:
    return {
        "id": str(product.id),
        "sku": product.sku,
        "slug": product.slug,
        "name": product.name,
        "description": product.description,
        "category": product.category,
        "price": _money(product.price),
        "inventory": product.inventory,
    }


def _cart(db: Session, user: ShopUser) -> ShopCart:
    cart = db.scalar(
        select(ShopCart)
        .options(selectinload(ShopCart.items))
        .where(ShopCart.user_id == user.id)
        .execution_options(populate_existing=True)
    )
    if cart is None:
        cart = ShopCart(user_id=user.id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
        cart = db.scalar(
            select(ShopCart)
            .options(selectinload(ShopCart.items))
            .where(ShopCart.id == cart.id)
            .execution_options(populate_existing=True)
        )
    return cart


def _cart_view(db: Session, cart: ShopCart) -> dict:
    products = (
        {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([i.product_id for i in cart.items])))}
        if cart.items
        else {}
    )
    lines, subtotal = [], Decimal("0.00")
    for item in cart.items:
        product = products.get(item.product_id)
        if product is None:
            continue
        line_total = product.price * item.quantity
        subtotal += line_total
        lines.append(
            {
                "id": str(item.id),
                "product": _product(product),
                "quantity": item.quantity,
                "line_total": _money(line_total),
            }
        )
    discount = Decimal("0.00")
    if cart.coupon_code:
        coupon = db.scalar(select(Coupon).where(Coupon.code == cart.coupon_code, Coupon.active.is_(True)))
        if coupon:
            discount = (subtotal * Decimal(coupon.percent_off) / Decimal(100)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
    return {
        "items": lines,
        "coupon_code": cart.coupon_code,
        "subtotal": _money(subtotal),
        "discount": _money(discount),
        "total": _money(max(Decimal("0.00"), subtotal - discount)),
    }


def _origin_ok(request: Request) -> None:
    origin = request.headers.get("origin")
    from automation.target import TARGET

    if origin and origin not in {"http://127.0.0.1:8200", "http://localhost:8200", TARGET}:
        raise HTTPException(403, detail="Request origin is not allowed")


def _current_user(request: Request, db: Session = Depends(get_db)) -> ShopUser:
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 256:
        raise HTTPException(401, detail="Authentication required")
    digest = hashlib.sha256(token.encode()).hexdigest()
    session = db.scalar(
        select(ShopSession).where(ShopSession.token_hash == digest, ShopSession.expires_at > datetime.now(UTC))
    )
    user = db.get(ShopUser, session.user_id) if session else None
    if not user or not user.active:
        raise HTTPException(401, detail="Authentication required")
    return user


def create_app(settings: ShopSettings | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.defect_demo and settings.environment != "test":
        raise ValueError("Defect behavior is allowed only in the isolated test environment")
    app = FastAPI(
        title="QualityShop", version="1.0.0", docs_url="/docs" if settings.environment != "production" else None
    )
    app.mount(
        "/static", StaticFiles(directory=str(__import__("pathlib").Path(__file__).parent / "static")), name="static"
    )

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(__import__("pathlib").Path(__file__).parent / "static" / "index.html")

    @app.get("/health")
    def health(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok", "service": "QualityShop"}

    @app.post("/api/auth/login")
    def login(payload: LoginInput, response: Response, db: Session = Depends(get_db)):
        normalized = str(payload.email).strip().lower()
        user = db.scalar(select(ShopUser).where(ShopUser.email == normalized))
        stored_hash = user.password_hash if user else _DUMMY_HASH
        try:
            valid = password_hasher.verify(stored_hash, payload.password)
        except (VerificationError, VerifyMismatchError):
            valid = False
        if not user or not user.active or not valid:
            raise HTTPException(401, detail="Invalid email or password")
        token = secrets.token_urlsafe(40)
        db.add(
            ShopSession(
                user_id=user.id,
                token_hash=hashlib.sha256(token.encode()).hexdigest(),
                expires_at=datetime.now(UTC) + timedelta(minutes=settings.session_minutes),
            )
        )
        db.commit()
        response.set_cookie(
            COOKIE,
            token,
            httponly=True,
            secure=settings.environment == "production",
            samesite="lax",
            max_age=settings.session_minutes * 60,
            path="/",
        )
        return {"id": str(user.id), "email": user.email, "full_name": user.full_name}

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, response: Response, db: Session = Depends(get_db)):
        _origin_ok(request)
        token = request.cookies.get(COOKIE)
        if token:
            digest = hashlib.sha256(token.encode()).hexdigest()
            session = db.scalar(select(ShopSession).where(ShopSession.token_hash == digest))
            if session:
                db.delete(session)
                db.commit()
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax")

    @app.get("/api/auth/me")
    def me(user: ShopUser = Depends(_current_user)):
        return {"id": str(user.id), "email": user.email, "full_name": user.full_name}

    @app.get("/api/products")
    def products(
        q: str | None = Query(default=None, max_length=120),
        category: str | None = Query(default=None, max_length=80),
        min_price: Decimal | None = Query(default=None, ge=0),
        max_price: Decimal | None = Query(default=None, ge=0),
        db: Session = Depends(get_db),
    ):
        if min_price is not None and max_price is not None and max_price < min_price:
            raise HTTPException(422, detail="max_price must be greater than or equal to min_price")
        stmt = select(Product).where(Product.active.is_(True))
        if q and q.strip():
            stmt = stmt.where(Product.name.ilike(f"%{q.strip()}%"))
        if category:
            stmt = stmt.where(Product.category == category)
        if min_price is not None:
            stmt = stmt.where(Product.price >= min_price)
        if max_price is not None:
            stmt = stmt.where(Product.price <= max_price)
        return [_product(p) for p in db.scalars(stmt.order_by(Product.name).limit(1000))]

    @app.get("/api/products/{slug}")
    def product(slug: str, db: Session = Depends(get_db)):
        item = db.scalar(select(Product).where(Product.slug == slug, Product.active.is_(True)))
        if item is None:
            raise HTTPException(404, detail="Product not found")
        return _product(item)

    @app.get("/api/cart")
    def cart(user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)):
        return _cart_view(db, _cart(db, user))

    @app.post("/api/cart/items", status_code=201)
    def add_cart_item(
        payload: CartItemInput, request: Request, user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)
    ):
        _origin_ok(request)
        cart = _cart(db, user)
        product = db.get(Product, payload.product_id)
        if product is None or not product.active:
            raise HTTPException(404, detail="Product not found")
        line = db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product.id))
        quantity = payload.quantity + (line.quantity if line else 0)
        if quantity > 20:
            raise HTTPException(422, detail="Cart quantity cannot exceed 20")
        if quantity > product.inventory:
            raise HTTPException(409, detail="Insufficient inventory")
        if line:
            line.quantity = quantity
        else:
            db.add(CartItem(cart_id=cart.id, product_id=product.id, quantity=quantity))
        db.commit()
        return _cart_view(db, _cart(db, user))

    @app.patch("/api/cart/items/{item_id}")
    def update_cart_item(
        item_id: uuid.UUID,
        payload: QuantityInput,
        request: Request,
        user: ShopUser = Depends(_current_user),
        db: Session = Depends(get_db),
    ):
        _origin_ok(request)
        cart = _cart(db, user)
        item = db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id))
        if not item:
            raise HTTPException(404, detail="Cart item not found")
        product = db.get(Product, item.product_id)
        if payload.quantity > product.inventory:
            raise HTTPException(409, detail="Insufficient inventory")
        item.quantity = payload.quantity
        db.commit()
        return _cart_view(db, _cart(db, user))

    @app.delete("/api/cart/items/{item_id}", status_code=204)
    def remove_cart_item(
        item_id: uuid.UUID, request: Request, user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)
    ):
        _origin_ok(request)
        cart = _cart(db, user)
        item = db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id))
        if not item:
            raise HTTPException(404, detail="Cart item not found")
        db.delete(item)
        db.commit()

    @app.post("/api/cart/coupon")
    def apply_coupon(
        payload: CouponInput, request: Request, user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)
    ):
        _origin_ok(request)
        coupon = db.scalar(select(Coupon).where(Coupon.code == payload.code, Coupon.active.is_(True)))
        if not coupon:
            raise HTTPException(422, detail="Coupon is invalid or expired")
        cart = _cart(db, user)
        cart.coupon_code = coupon.code
        db.commit()
        return _cart_view(db, _cart(db, user))

    @app.delete("/api/cart/coupon")
    def remove_coupon(request: Request, user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)):
        _origin_ok(request)
        cart = _cart(db, user)
        cart.coupon_code = None
        db.commit()
        return _cart_view(db, _cart(db, user))

    @app.post("/api/checkout", status_code=201)
    def checkout(
        payload: CheckoutInput, request: Request, user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)
    ):
        _origin_ok(request)
        cart = db.scalar(
            select(ShopCart).options(selectinload(ShopCart.items)).where(ShopCart.user_id == user.id).with_for_update()
        )
        if not cart or not cart.items:
            raise HTTPException(409, detail="Cart is empty")
        product_ids = [line.product_id for line in cart.items]
        products_by_id = {
            p.id: p for p in db.scalars(select(Product).where(Product.id.in_(product_ids)).with_for_update())
        }
        subtotal = Decimal("0.00")
        for line in cart.items:
            product = products_by_id.get(line.product_id)
            if product is None or product.inventory < line.quantity:
                raise HTTPException(409, detail="Insufficient inventory")
            subtotal += product.price * line.quantity
        discount = Decimal("0.00")
        coupon = (
            db.scalar(select(Coupon).where(Coupon.code == cart.coupon_code, Coupon.active.is_(True)))
            if cart.coupon_code
            else None
        )
        if cart.coupon_code and not coupon:
            raise HTTPException(409, detail="Applied coupon is no longer valid")
        if coupon:
            percent = 10 if settings.defect_demo and coupon.code == "DEMO20" else coupon.percent_off
            discount = (subtotal * Decimal(percent) / Decimal(100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total = max(Decimal("0.00"), subtotal - discount)
        order = ShopOrder(
            order_number=f"QS-{secrets.token_hex(6).upper()}",
            user_id=user.id,
            status="PLACED",
            subtotal=subtotal,
            discount=discount,
            total=total,
            coupon_code=cart.coupon_code,
        )
        for line in cart.items:
            product = products_by_id[line.product_id]
            product.inventory -= line.quantity
            order.items.append(
                ShopOrderItem(
                    product_id=product.id, product_name=product.name, unit_price=product.price, quantity=line.quantity
                )
            )
        order.payment = SimulatedPayment(reference=f"SIM-{secrets.token_hex(5).upper()}")
        db.add(order)
        cart.items.clear()
        cart.coupon_code = None
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, detail="Checkout could not be completed") from None
        return _order_view(order)

    def _order_view(order: ShopOrder) -> dict:
        return {
            "id": str(order.id),
            "order_number": order.order_number,
            "status": order.status,
            "subtotal": _money(order.subtotal),
            "discount": _money(order.discount),
            "total": _money(order.total),
            "coupon_code": order.coupon_code,
            "payment": "SIMULATED",
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "items": [
                {"product_name": i.product_name, "unit_price": _money(i.unit_price), "quantity": i.quantity}
                for i in order.items
            ],
        }

    @app.get("/api/orders")
    def orders(user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)):
        rows = db.scalars(
            select(ShopOrder)
            .options(selectinload(ShopOrder.items), selectinload(ShopOrder.payment))
            .where(ShopOrder.user_id == user.id)
            .order_by(ShopOrder.created_at.desc())
            .limit(100)
        )
        return [_order_view(row) for row in rows]

    @app.post("/api/orders/{order_id}/cancel")
    def cancel_order(
        order_id: uuid.UUID, request: Request, user: ShopUser = Depends(_current_user), db: Session = Depends(get_db)
    ):
        _origin_ok(request)
        order = db.scalar(
            select(ShopOrder)
            .options(selectinload(ShopOrder.items))
            .where(ShopOrder.id == order_id, ShopOrder.user_id == user.id)
            .with_for_update()
        )
        if not order:
            raise HTTPException(404, detail="Order not found")
        if order.status != "PLACED":
            raise HTTPException(409, detail="Order cannot be cancelled")
        for line in order.items:
            if line.product_id:
                product = db.scalar(select(Product).where(Product.id == line.product_id).with_for_update())
                if product:
                    product.inventory += line.quantity
        order.status = "CANCELLED"
        db.commit()
        return _order_view(order)

    return app


app = create_app()

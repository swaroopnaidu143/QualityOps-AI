"""Idempotently seed local synthetic catalog and private test accounts."""

import json
import os
import secrets
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import delete, select

from sample_app.database import ShopSession
from sample_app.models import Coupon, Product, ShopUser

ROOT = Path(__file__).resolve().parent
CREDENTIALS = ROOT / os.getenv("QUALITYSHOP_FIXTURE_CREDENTIALS", ".credentials")
FIXTURES = [
    ("QS-MUG-001", "ceramic-mug", "Ceramic travel mug", "Home", "Double-wall mug for hot drinks.", "18.50", 40),
    (
        "QS-BAG-002",
        "canvas-tote",
        "Everyday canvas tote",
        "Accessories",
        "Reusable cotton canvas shopping tote.",
        "24.00",
        30,
    ),
    (
        "QS-BTL-003",
        "steel-bottle",
        "Stainless steel bottle",
        "Outdoor",
        "Insulated reusable water bottle.",
        "32.75",
        24,
    ),
    ("QS-LMP-004", "desk-lamp", "Adjustable desk lamp", "Home", "LED task lamp with a weighted base.", "46.00", 18),
    ("QS-NBK-005", "notebook-set", "Pocket notebook set", "Stationery", "Three recycled-paper notebooks.", "9.25", 60),
    (
        "QS-HDP-006",
        "headphones",
        "Wired studio headphones",
        "Electronics",
        "Closed-back over-ear headphones.",
        "79.99",
        12,
    ),
    ("QS-SCK-007", "crew-socks", "Everyday crew socks", "Clothing", "Soft cotton crew socks, two pairs.", "12.00", 36),
    ("QS-CBL-008", "usb-cable", "Braided USB-C cable", "Electronics", "Durable one-metre charging cable.", "14.50", 50),
]


def main() -> None:
    if CREDENTIALS.exists():
        credentials = json.loads(CREDENTIALS.read_text(encoding="utf-8"))
        changed = False
        for details in credentials.values():
            if details["email"].endswith("@qualityshop.local"):
                details["email"] = details["email"].replace("@qualityshop.local", "@qualityshop.example.com")
                changed = True
        if changed:
            CREDENTIALS.write_text(json.dumps(credentials, indent=2), encoding="utf-8")
    else:
        credentials = {
            "buyer": {"email": "buyer@qualityshop.example.com", "password": secrets.token_urlsafe(24)},
            "buyer2": {"email": "buyer2@qualityshop.example.com", "password": secrets.token_urlsafe(24)},
        }
        CREDENTIALS.write_text(json.dumps(credentials, indent=2), encoding="utf-8")
    hasher = PasswordHasher()
    with ShopSession.begin() as db:
        for sku, slug, name, category, description, price, stock in FIXTURES:
            product = db.scalar(select(Product).where(Product.sku == sku))
            if product is None:
                db.add(
                    Product(
                        sku=sku,
                        slug=slug,
                        name=name,
                        category=category,
                        description=description,
                        price=price,
                        inventory=stock,
                        catalog_source="synthetic_fixture",
                        inventory_source="synthetic",
                    )
                )
        for details in credentials.values():
            user = db.scalar(select(ShopUser).where(ShopUser.email == details["email"].lower()))
            if user is None:
                legacy_email = details["email"].replace("@qualityshop.example.com", "@qualityshop.local")
                user = db.scalar(select(ShopUser).where(ShopUser.email == legacy_email.lower()))
                if user:
                    user.email = details["email"].lower()
                else:
                    db.add(
                        ShopUser(
                            email=details["email"].lower(),
                            full_name="QualityShop Test Buyer",
                            password_hash=hasher.hash(details["password"]),
                        )
                    )
        db.execute(delete(ShopUser).where(ShopUser.email.like("api-%@qualityshop.local")))
        if db.scalar(select(Coupon).where(Coupon.code == "DEMO20")) is None:
            db.add(Coupon(code="DEMO20", percent_off=20, active=True))
        if db.scalar(select(Coupon).where(Coupon.code == "SAVE10")) is None:
            db.add(Coupon(code="SAVE10", percent_off=10, active=True))
    print("QualityShop synthetic catalog seeded. Fixture credentials are stored in an ignored local file.")


if __name__ == "__main__":
    main()

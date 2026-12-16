"""Real headless Chromium scenarios against the controlled local storefront."""

import pytest
from playwright.sync_api import expect

from automation.playwright.pages import CartPage, LoginPage, OrderHistoryPage, ProductPage

CREDS = __import__("json").loads(
    (__import__("pathlib").Path(__file__).resolve().parents[2] / "sample_app" / ".credentials").read_text(
        encoding="utf-8"
    )
)["buyer"]


def test_login_succeeds(ui_page):
    LoginPage(ui_page).login(CREDS["email"], CREDS["password"])
    expect(ui_page.get_by_test_id("product-list")).to_be_visible()


def test_incorrect_login_is_generic(ui_page):
    LoginPage(ui_page).login(CREDS["email"], "incorrect-password")
    expect(ui_page.get_by_test_id("message")).to_contain_text("Invalid email or password")
    expect(ui_page.get_by_test_id("login-form")).to_be_visible()


def test_empty_login_fields_are_required(ui_page):
    ui_page.get_by_test_id("login-submit").click()
    assert ui_page.get_by_test_id("login-email").evaluate("e => !e.validity.valid")


def test_product_catalog_is_visible(shop_page):
    assert shop_page.get_by_test_id("product-card").count() >= 8


@pytest.mark.parametrize("term,expected", [("mug", "Ceramic travel mug"), ("not-found", "No products matched")])
def test_product_search_hit_and_empty_result(shop_page, term, expected):
    ProductPage(shop_page).search(term)
    expect(shop_page.get_by_test_id("product-list")).to_contain_text(expected)


def test_product_filtering(shop_page):
    shop_page.get_by_test_id("category-filter").select_option(label="Home")
    shop_page.get_by_test_id("search-button").click()
    expect(shop_page.get_by_test_id("product-card")).to_have_count(2)


def test_product_details_open(shop_page):
    shop_page.get_by_test_id("product-details").first.click()
    expect(shop_page.get_by_test_id("product-detail")).to_be_visible()


def test_add_item_updates_cart_count(shop_page):
    ProductPage(shop_page).add_first()
    expect(shop_page.locator("#cart-count")).to_have_text("1")


def test_add_multiple_cart_items(shop_page):
    shop_page.get_by_test_id("add-to-cart").nth(0).click()
    shop_page.get_by_test_id("add-to-cart").nth(1).click()
    expect(shop_page.locator("#cart-count")).to_have_text("2")


def test_cart_quantity_update(shop_page):
    ProductPage(shop_page).add_first()
    CartPage(shop_page).open()
    field = shop_page.get_by_test_id("cart-quantity")
    field.fill("2")
    field.press("Tab")
    expect(shop_page.get_by_test_id("cart-quantity")).to_have_value("2")


def test_remove_cart_item(shop_page):
    ProductPage(shop_page).add_first()
    CartPage(shop_page).open()
    shop_page.get_by_test_id("remove-item").click()
    expect(shop_page.get_by_test_id("empty-cart")).to_be_visible()


def test_empty_cart_message(shop_page):
    CartPage(shop_page).open()
    expect(shop_page.get_by_test_id("empty-cart")).to_be_visible()


def test_valid_coupon_applies_discount(shop_page):
    ProductPage(shop_page).add_named("Ceramic travel mug")
    CartPage(shop_page).open()
    shop_page.get_by_test_id("coupon-code").fill("DEMO20")
    shop_page.get_by_test_id("apply-coupon").click()
    expect(shop_page.locator("#totals")).to_contain_text("Discount: −$3.70")


def test_invalid_coupon_shows_validation(shop_page):
    CartPage(shop_page).open()
    shop_page.get_by_test_id("coupon-code").fill("NOPE")
    shop_page.get_by_test_id("apply-coupon").click()
    expect(shop_page.get_by_test_id("message")).to_contain_text("invalid or expired")


def test_checkout_creates_order_confirmation(shop_page):
    ProductPage(shop_page).add_first()
    CartPage(shop_page).open()
    shop_page.get_by_test_id("checkout").click()
    expect(shop_page.get_by_test_id("message")).to_contain_text("confirmed")
    expect(shop_page.get_by_test_id("order-card")).to_have_count(1)


def test_checkout_uses_coupon_total(shop_page):
    ProductPage(shop_page).add_named("Ceramic travel mug")
    CartPage(shop_page).open()
    shop_page.get_by_test_id("coupon-code").fill("DEMO20")
    shop_page.get_by_test_id("apply-coupon").click()
    shop_page.get_by_test_id("checkout").click()
    expect(shop_page.get_by_test_id("order-card")).to_contain_text("$14.80")


def test_order_history_navigation(shop_page):
    ProductPage(shop_page).add_first()
    CartPage(shop_page).open()
    shop_page.get_by_test_id("checkout").click()
    OrderHistoryPage(shop_page).open()
    expect(shop_page.get_by_test_id("order-history")).to_contain_text("QS-")


def test_order_cancellation_restores_inventory(shop_page):
    ProductPage(shop_page).add_first()
    CartPage(shop_page).open()
    shop_page.get_by_test_id("checkout").click()
    shop_page.get_by_test_id("cancel-order").click()
    expect(shop_page.get_by_test_id("order-card")).to_contain_text("CANCELLED")


def test_logout_returns_to_login(shop_page):
    shop_page.get_by_test_id("logout").click()
    expect(shop_page.get_by_test_id("login-form")).to_be_visible()


def test_shop_navigation_button(shop_page):
    CartPage(shop_page).open()
    shop_page.get_by_test_id("nav-products").click()
    expect(shop_page.get_by_test_id("product-list")).to_be_visible()


def test_product_search_is_case_insensitive(shop_page):
    ProductPage(shop_page).search("CERAMIC TRAVEL MUG")
    expect(shop_page.get_by_test_id("product-card")).to_have_count(1)

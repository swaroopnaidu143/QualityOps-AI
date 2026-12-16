"""Small Page Object Model wrappers using accessible and stable locators."""

from playwright.sync_api import Page, expect


class LoginPage:
    def __init__(self, page: Page):
        self.page = page

    def login(self, email: str, password: str):
        self.page.get_by_test_id("login-email").fill(email)
        self.page.get_by_test_id("login-password").fill(password)
        self.page.get_by_test_id("login-submit").click()

    def visible(self):
        expect(self.page.get_by_test_id("login-form")).to_be_visible()


class ProductPage:
    def __init__(self, page: Page):
        self.page = page

    def search(self, value: str):
        self.page.get_by_test_id("product-search").fill(value)
        self.page.get_by_test_id("search-button").click()

    def add_first(self):
        self.page.get_by_test_id("add-to-cart").first.click()

    def add_named(self, name: str):
        self.page.get_by_test_id("product-card").filter(has_text=name).get_by_test_id("add-to-cart").click()


class SearchPage(ProductPage):
    pass


class CartPage:
    def __init__(self, page: Page):
        self.page = page

    def open(self):
        self.page.get_by_test_id("nav-cart").click()


class CheckoutPage(CartPage):
    def checkout(self):
        self.page.get_by_test_id("checkout").click()


class OrderHistoryPage:
    def __init__(self, page: Page):
        self.page = page

    def open(self):
        self.page.get_by_test_id("nav-orders").click()

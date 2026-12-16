"""Actual Chromium checks for the local React app and FastAPI, PostgreSQL and Redis."""

import secrets
import uuid
from pathlib import Path

import pytest
from backend.app.auth.passwords import hash_password
from backend.app.core.config import get_settings
from backend.app.db.session import SessionLocal
from backend.app.models.user import User, UserRole
from playwright.sync_api import Page, expect
from sqlalchemy import delete

FRONTEND = "http://127.0.0.1:5174"
API = "http://127.0.0.1:8100/api/v1"
SCREENSHOTS = Path(__file__).resolve().parents[3] / "artifacts" / "frontend-stage5a"


@pytest.fixture
def monitor(page):
    faults = []
    console = []
    responses = []
    page.on("pageerror", lambda error: faults.append(str(error)))
    page.on("console", lambda message: console.append(message.text) if message.type == "error" else None)
    page.on(
        "response",
        lambda response: responses.append((response.url, response.status)) if response.url.startswith(API) else None,
    )
    yield responses
    unexpected = [entry for entry in responses if entry[1] >= 400 and entry != (f"{API}/auth/login", 401)]
    assert not faults, faults
    assert not unexpected, unexpected
    assert all("401" in message for message in console), console


@pytest.fixture
def local_viewer():
    settings = get_settings()
    assert settings.app_env == "development" and settings.postgres_host in ("127.0.0.1", "localhost")
    user_id = uuid.uuid4()
    email = f"stage5-browser-{user_id.hex}@example.com"
    password = secrets.token_urlsafe(28)
    with SessionLocal.begin() as db:
        db.add(
            User(
                id=user_id,
                email=email,
                full_name="Browser Verification Viewer",
                password_hash=hash_password(password),
                role=UserRole.VIEWER,
            )
        )
    try:
        yield email, password
    finally:
        with SessionLocal.begin() as db:
            db.execute(delete(User).where(User.id == user_id, User.email == email))


def screenshot(page: Page, name: str, *, full_page=True):
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=SCREENSHOTS / f"{name}.png", full_page=full_page, animations="disabled")


def dashboard(page):
    page.goto(FRONTEND)
    with page.expect_response(lambda response: response.url.startswith(f"{API}/dashboard/overview")) as pending:
        page.get_by_role("button", name="Explore Live Demo").click()
    assert pending.value.ok
    expect(page.get_by_role("heading", name="Quality overview", exact=True)).to_be_visible()
    expect(page.get_by_text("Demo Workspace - Read-only access")).to_be_visible()
    return pending.value.json()


def test_landing_page_and_navigation(page, monitor):
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.goto(FRONTEND)
    expect(page.get_by_role("heading", level=1)).to_contain_text("Improve software reliability")
    screenshot(page, "landing-desktop")
    page.get_by_role("link", name="Architecture", exact=True).first.click()
    expect(page.get_by_role("heading", name="How a test becomes a tracked result.")).to_be_visible()
    expect(page.get_by_role("link", name="View GitHub")).to_have_count(0)
    page.get_by_role("link", name="Sign In").first.click()
    expect(page.get_by_role("heading", name="Sign in", exact=True)).to_be_visible()


def test_login_validation_visibility_and_rejected_credentials(page, monitor):
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.goto(f"{FRONTEND}/dashboard")
    expect(page).to_have_url(f"{FRONTEND}/login")
    screenshot(page, "login")
    page.get_by_label("Email address").fill("invalid-address")
    page.get_by_label("Password", exact=True).fill("intentionally-invalid-test-input")
    page.get_by_role("button", name="Sign In", exact=True).click()
    assert not page.get_by_label("Email address").evaluate("(field) => field.validity.valid")
    page.get_by_label("Email address").fill(f"missing-{uuid.uuid4().hex}@example.com")
    page.get_by_role("button", name="Show password").click()
    expect(page.get_by_label("Password", exact=True)).to_have_attribute("type", "text")
    page.get_by_role("button", name="Hide password").click()
    with page.expect_response(lambda response: response.url == f"{API}/auth/login") as pending:
        page.get_by_role("button", name="Sign In", exact=True).click()
    assert pending.value.status == 401
    expect(page.get_by_role("alert")).to_have_text("Email or password is incorrect.")


def test_demo_dashboard_filters_security_refresh_theme_and_exit(page, monitor):
    page.set_viewport_size({"width": 1440, "height": 1010})
    page.goto(FRONTEND)
    with page.expect_response(f"{API}/auth/demo") as auth_response:
        page.get_by_role("button", name="Explore Live Demo").click()
    token = auth_response.value.json()["access_token"]
    expect(page.get_by_role("heading", name="Quality overview", exact=True)).to_be_visible()
    expect(page.get_by_text("Demo Workspace - Read-only access")).to_be_visible()
    expect(page.get_by_role("heading", name="Recent executions")).to_be_visible()
    response = page.request.get(f"{API}/projects", headers={"Authorization": f"Bearer {token}"})
    assert response.ok and len(response.json()["items"]) == 1
    project = response.json()["items"][0]
    denied = page.request.post(
        f"{API}/executions",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": uuid.uuid4().hex},
        data={"project_id": project["id"], "suite_id": str(uuid.uuid4()), "runner": "API"},
    )
    assert denied.status == 403
    assert page.request.get(f"{API}/users", headers={"Authorization": f"Bearer {token}"}).status == 403
    expect(page.get_by_role("button", name="Run tests")).to_have_count(0)
    expect(page.get_by_role("link", name="Users")).to_have_count(0)
    expect(page.get_by_role("heading", name="Execution activity")).to_be_visible()
    screenshot(page, "dashboard-desktop")
    with page.expect_response(lambda response: "days=7" in response.url) as filtered:
        page.get_by_label("Date range").select_option("7")
    assert filtered.value.json()["synthetic"]
    page.get_by_role("button", name="Refresh dashboard").click()
    expect(page.get_by_role("status")).to_have_text("Dashboard refreshed.")
    page.get_by_role("button", name="Collapse sidebar").click()
    expect(page.get_by_role("button", name="Expand sidebar")).to_be_visible()
    page.get_by_role("button", name="Expand sidebar").click()
    page.get_by_role("button", name="Use dark theme").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.get_by_role("button", name="Dismiss notification").click()
    screenshot(page, "dashboard-dark")
    with page.expect_response(f"{API}/auth/logout") as logout:
        page.get_by_role("button", name="Exit Demo").click()
    assert logout.value.status == 204
    expect(page).to_have_url(f"{FRONTEND}/")
    assert page.request.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status == 401
    assert any(url.startswith(f"{API}/dashboard/overview") for url, status in monitor if status == 200)


def test_mobile_dashboard_has_no_page_overflow_and_navigation_is_keyboard_accessible(page, monitor):
    page.set_viewport_size({"width": 390, "height": 844})
    data = dashboard(page)
    assert data["synthetic"] and data["test_cases"] > 0
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    expect(page.get_by_role("heading", name="Execution activity")).to_be_visible()
    assert page.locator(".table-scroll").evaluate("(panel) => panel.scrollWidth <= panel.clientWidth")
    screenshot(page, "dashboard-mobile")
    page.get_by_role("button", name="Open navigation").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog", name="Workspace navigation")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog", name="Workspace navigation")).not_to_be_visible()


def test_real_session_restoration_and_logout(page, context, local_viewer, monitor):
    page.goto(f"{FRONTEND}/login")
    email, password = local_viewer
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    with page.expect_response(f"{API}/auth/login") as signed_in:
        page.get_by_role("button", name="Sign In", exact=True).click()
    assert signed_in.value.ok
    expect(page.get_by_role("heading", name="Quality overview", exact=True)).to_be_visible()
    assert any(
        cookie["httpOnly"] and cookie["name"] == get_settings().auth_cookie_name
        for cookie in context.cookies(API + "/auth")
    )
    assert page.evaluate("Object.keys(sessionStorage)") == ["qualityops-session"]
    assert "qualityops-session" not in page.evaluate("Object.keys(localStorage)")
    with page.expect_response(f"{API}/auth/refresh") as refreshed:
        page.reload()
    assert refreshed.value.ok
    expect(page.get_by_role("heading", name="Quality overview", exact=True)).to_be_visible()
    page.get_by_label("User profile", exact=True).click()
    expect(page.get_by_text("Browser Verification Viewer").last).to_be_visible()
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(f"{FRONTEND}/login")
    assert not context.cookies(API + "/auth")

"""Live final browser smoke on the local portfolio and monitoring stack."""

import secrets
import uuid
from pathlib import Path

import pytest
from backend.app.db.session import SessionLocal
from backend.app.models.user import User, UserRole
from playwright.sync_api import expect

SITE = "http://127.0.0.1:5174"
API = "http://127.0.0.1:8100/api/v1"
SHOTS = Path(__file__).resolve().parents[3] / "artifacts" / "release"


@pytest.fixture
def checked(page):
    faults = []
    responses = []
    page.on("pageerror", lambda error: faults.append(str(error)))
    page.on(
        "response",
        lambda response: responses.append(response.status)
        if response.url.startswith(API) and response.status >= 400
        else None,
    )
    page.set_viewport_size({"width": 1440, "height": 1000})
    yield
    assert not faults and not responses, (faults, responses)


def capture(page, name, *, full_page=True):
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=SHOTS / f"{name}.png", full_page=full_page, animations="disabled")


def nav(page, title):
    page.get_by_role("navigation", name="Workspace").get_by_role("link", name=title, exact=True).click()
    expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()


def test_recruiter_can_view_ai_performance_exports_and_remains_read_only(page, checked):
    page.goto(SITE)
    expect(page.get_by_role("heading", name="Engineering results")).to_be_visible()
    capture(page, "landing")
    page.get_by_role("button", name="Explore Live Demo").click()
    expect(page.get_by_role("heading", name="Quality overview", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Recent executions")).to_be_visible()
    capture(page, "dashboard")
    nav(page, "AI Testing")
    expect(page.get_by_role("heading", name="Offline rule-based example")).to_be_visible()
    expect(page.get_by_role("button", name="Generate review candidates")).to_have_count(0)
    capture(page, "ai-testing")
    nav(page, "AI Failure Analysis")
    expect(page.get_by_role("heading", name="Root-cause hypothesis")).to_be_visible()
    capture(page, "ai-analysis")
    nav(page, "Performance")
    expect(page.get_by_role("heading", name="QualityShop read profile")).to_be_visible()
    expect(page.get_by_text("P95 latency (ms)", exact=True)).to_be_visible()
    capture(page, "performance")
    nav(page, "Reports")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download performance CSV").click()
    assert downloaded.value.suggested_filename == "qualityops-performance.csv"
    expect(page.get_by_role("link", name="Administration", exact=True)).to_have_count(0)
    expect(page.get_by_role("link", name="Infrastructure Monitoring", exact=True)).to_have_count(0)
    nav(page, "Defects")
    expect(page.get_by_text("$900.00", exact=True)).to_be_visible()
    capture(page, "defects")
    nav(page, "Data Quality")
    expect(page.get_by_text("541,909", exact=True)).to_be_visible()
    capture(page, "data-quality")
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_label("User profile", exact=True).click()
    page.get_by_role("button", name="Exit Demo").click()
    expect(page).to_have_url(f"{SITE}/")


@pytest.fixture
def monitoring_engineer():
    from backend.app.auth.passwords import hash_password
    from backend.app.core.config import get_settings

    settings = get_settings()
    assert settings.app_env == "development" and settings.postgres_host in {"127.0.0.1", "localhost"}
    user_id = uuid.uuid4()
    email = f"monitor-proof-{user_id.hex}@example.com"
    password = secrets.token_urlsafe(24)
    with SessionLocal.begin() as db:
        db.add(
            User(
                id=user_id,
                full_name="Local monitor verification",
                email=email,
                role=UserRole.ENGINEER,
                password_hash=hash_password(password),
            )
        )
    try:
        yield email, password
    finally:
        with SessionLocal.begin() as db:
            db.get(User, user_id).is_active = False


def test_engineer_sees_live_monitoring_history(page, checked, monitoring_engineer):
    email, password = monitoring_engineer
    page.goto(f"{SITE}/login")
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign In", exact=True).click()
    nav(page, "Infrastructure Monitoring")
    expect(page.get_by_text("Healthy dependencies", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Requests per second", exact=True)).to_be_visible()
    expect(page.get_by_text("Monitoring history unavailable", exact=True)).to_have_count(0)
    capture(page, "monitoring")

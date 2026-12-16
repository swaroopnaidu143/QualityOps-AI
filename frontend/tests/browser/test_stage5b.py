"""Live Chromium checks against the local QualityOps frontend and API."""

import secrets
import uuid
from pathlib import Path

import pytest
from backend.app.auth.passwords import hash_password
from backend.app.core.config import get_settings
from backend.app.db.session import SessionLocal
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.test_suite import SuiteStatus, TestSuite
from backend.app.models.user import User, UserRole
from playwright.sync_api import expect

SITE = "http://127.0.0.1:5174"
API = "http://127.0.0.1:8100/api/v1"
SHOTS = Path(__file__).resolve().parents[3] / "artifacts" / "frontend-stage5b"


def capture(page, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=SHOTS / f"{name}.png", full_page=True, animations="disabled")


@pytest.fixture
def browser_health(page):
    errors = []
    failed_calls = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "response",
        lambda response: failed_calls.append((response.url, response.status))
        if response.url.startswith(API) and response.status >= 400
        else None,
    )
    page.set_viewport_size({"width": 1440, "height": 1010})
    yield
    assert not errors and not failed_calls, (errors, failed_calls)


@pytest.fixture
def verification_engineer():
    settings = get_settings()
    assert settings.app_env == "development" and settings.postgres_host in ("127.0.0.1", "localhost")
    user_id, project_id, suite_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    email = f"module-check-{user_id.hex}@example.com"
    password = secrets.token_urlsafe(28)
    with SessionLocal.begin() as db:
        db.add_all(
            [
                User(
                    id=user_id,
                    email=email,
                    full_name="Module Verification Engineer",
                    role=UserRole.ENGINEER,
                    password_hash=hash_password(password),
                ),
                Project(id=project_id, name="Stage 5B browser verification", slug=f"stage5b-{project_id.hex}"),
            ]
        )
        db.flush()
        db.add_all(
            [
                ProjectMembership(project_id=project_id, user_id=user_id),
                TestSuite(
                    id=suite_id,
                    project_id=project_id,
                    name="Stage 5B verification suite",
                    created_by=user_id,
                    status=SuiteStatus.ACTIVE,
                ),
            ]
        )
    try:
        yield email, password, str(project_id), str(suite_id)
    finally:
        with SessionLocal.begin() as db:
            db.get(User, user_id).is_active = False
            db.get(Project, project_id).status = ProjectStatus.ARCHIVED


def nav(page, label):
    page.get_by_role("navigation", name="Workspace").get_by_role("link", name=label, exact=True).click()
    expect(page.get_by_role("heading", name=label, exact=True)).to_be_visible()


def test_public_achievements_and_recruiter_module_navigation(page, browser_health):
    page.goto(SITE)
    expect(page.get_by_role("heading", name="Engineering results")).to_be_visible()
    expect(page.get_by_text("541,909", exact=True)).to_be_visible()
    capture(page, "landing")
    with page.expect_response(f"{API}/auth/demo") as auth:
        page.get_by_role("button", name="Explore Live Demo").click()
    auth_result = auth.value.json()
    token = {"Authorization": f"Bearer {auth_result['access_token']}"}
    expect(page.get_by_text("Demo Workspace - Read-only access")).to_be_visible()
    expect(page.get_by_role("link", name="Administration")).to_have_count(0)
    nav(page, "Test Cases")
    expect(page.get_by_role("button", name="Customer can sign in", exact=True)).to_be_visible()
    page.get_by_label("Search cases").fill("Cart subtotal")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_role("button", name="Cart subtotal is calculated")).to_be_visible()
    expect(page.get_by_role("button", name="Customer can sign in", exact=True)).to_have_count(0)
    page.get_by_role("button", name="Cart subtotal is calculated").click()
    expect(page.get_by_role("heading", name="Version history")).to_be_visible()
    expect(page.get_by_role("button", name="Edit case")).to_have_count(0)
    capture(page, "test-cases")
    nav(page, "Test Suites")
    page.get_by_role("button", name="Example Checkout").click()
    expect(page.get_by_text("Order confirmation is shown")).to_be_visible()
    capture(page, "test-suites")
    nav(page, "Test Plans")
    page.get_by_role("button", name="Sample Release Test Plan").click()
    expect(page.get_by_text("Example Shopping Cart", exact=True)).to_be_visible()
    capture(page, "test-plans")
    nav(page, "Executions")
    expect(page.get_by_role("heading", name="Verified execution examples")).to_be_visible()
    expect(page.get_by_role("heading", name="Synthetic sample history")).to_be_visible()
    expect(page.get_by_text("Final verification", exact=True)).to_have_count(2)
    expect(page.get_by_role("button", name="Run tests")).to_have_count(0)
    capture(page, "executions")
    nav(page, "Defects")
    expect(page.get_by_role("heading", name="Checkout total mismatch")).to_be_visible()
    expect(page.get_by_text("$900.00", exact=True)).to_be_visible()
    capture(page, "defects")
    nav(page, "Data Quality")
    expect(page.get_by_text("135,080", exact=True)).to_be_visible()
    expect(page.get_by_text("5,270", exact=True)).to_be_visible()
    capture(page, "data-quality")

    project = page.request.get(f"{API}/projects", headers=token).json()["items"][0]
    execution_denied = page.request.post(
        f"{API}/executions",
        headers={**token, "Idempotency-Key": uuid.uuid4().hex},
        data={"project_id": project["id"], "suite_id": str(uuid.uuid4()), "runner": "API"},
    ).status
    assert execution_denied == 403
    case_denied = page.request.post(
        f"{API}/test-cases",
        headers=token,
        data={
            "project_id": project["id"],
            "title": "Denied demo change",
            "steps": [{"action": "Verify permissions"}],
            "test_type": "POSITIVE",
            "expected_result": "Denied",
        },
    ).status
    assert case_denied == 404
    directory_denied = page.request.get(f"{API}/users", headers=token).status
    assert directory_denied == 403
    page.get_by_role("button", name="Exit Demo").click()
    expect(page).to_have_url(f"{SITE}/")


def test_engineer_can_edit_cases_record_versions_run_and_update_defects(page, browser_health, verification_engineer):
    email, password, project, suite = verification_engineer
    page.goto(f"{SITE}/login")
    page.get_by_label("Email address").fill(email)
    page.get_by_label("Password", exact=True).fill(password)
    with page.expect_response(f"{API}/auth/login") as auth:
        page.get_by_role("button", name="Sign In", exact=True).click()
    assert auth.value.ok
    token = {"Authorization": f"Bearer {auth.value.json()['access_token']}"}
    nav(page, "Test Cases")
    page.get_by_role("button", name="New test case").click()
    page.locator('form select[name="project"]').select_option(project)
    page.locator('form input[name="title"]').fill("Browser verification case")
    page.get_by_label("Action 1", exact=True).fill("Submit the controlled scenario")
    page.get_by_label("Expected result", exact=True).fill("A verification result is recorded")
    page.get_by_role("button", name="Save test case").click()
    page.get_by_role("button", name="Edit case").click()
    page.locator('form input[name="title"]').fill("Browser verification revised")
    page.get_by_role("button", name="Save test case").click()
    expect(
        page.locator("summary").filter(has_text="Version 1").filter(has_text="Browser verification case")
    ).to_be_visible()

    nav(page, "Executions")
    workers = page.request.get(f"{API}/workers/health", headers=token)
    assert workers.ok and workers.json()["queues"].get("qualityops.stage4.general", 0) >= 1
    page.get_by_role("button", name="Run tests").click()
    page.locator('form select[name="project"]').select_option(project)
    page.locator('form select[name="suite"]').select_option(suite)
    page.locator('form select[name="runner"]').select_option("DATABASE")
    with page.expect_response(
        lambda response: response.url == f"{API}/executions" and response.request.method == "POST"
    ) as queued:
        page.get_by_role("button", name="Queue execution").click()
    assert queued.value.status == 202
    expect(page.get_by_role("heading", name="Scenario results")).to_be_visible(timeout=90000)
    page.get_by_role("button", name="View report").click()
    expect(page.get_by_role("button", name="Close preview")).to_be_visible()
    capture(page, "execution-evidence")

    fixture = page.request.post(
        f"{API}/defects",
        headers=token,
        data={
            "project_id": project,
            "title": "Browser verification defect fixture",
            "description": "Test-only status fixture",
            "expected_result": "Expected fixture outcome",
            "actual_result": "Observed fixture outcome",
        },
    )
    assert fixture.status == 201
    nav(page, "Defects")
    page.get_by_role("button", name="Browser verification defect fixture").click()
    expect(page.get_by_text("Observed fixture outcome")).to_be_visible()
    page.get_by_label("Change status").select_option("INVESTIGATING")
    with page.expect_response(
        lambda response: "/defects/" in response.url and response.request.method == "PATCH"
    ) as updated:
        page.get_by_role("button", name="Update status").click()
    assert updated.value.ok and updated.value.json()["status"] == "INVESTIGATING"

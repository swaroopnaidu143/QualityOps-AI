"""Idempotently seed explicitly synthetic, isolated recruiter demo content."""

import argparse
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from backend.app.auth.passwords import hash_password
from backend.app.core.config import get_settings
from backend.app.db.session import SessionLocal
from backend.app.models.project import Project, ProjectStatus
from backend.app.models.test_case import (
    AutomationType,
    TestCase,
    TestCaseStatus,
    TestCategory,
    TestPriority,
)
from backend.app.models.test_environment import EnvironmentType, TestEnvironment
from backend.app.models.test_plan import PlanStatus, TestPlan, TestPlanSuite
from backend.app.models.test_run import ResultStatus, RunSource, RunStatus, TestResult, TestRun
from backend.app.models.test_suite import SuiteStatus, TestSuite, TestSuiteCase
from backend.app.models.user import User, UserRole

SCENARIOS = [
    ("Customer can sign in", TestCategory.POSITIVE, "Valid credentials open account dashboard"),
    ("Invalid password is rejected", TestCategory.NEGATIVE, "A generic error is shown and session is not created"),
    ("Cart quantity boundary", TestCategory.BOUNDARY, "Quantity limits are enforced at the boundary"),
    ("Cart subtotal is calculated", TestCategory.POSITIVE, "Subtotal equals item prices multiplied by quantity"),
    ("Unavailable item cannot be checked out", TestCategory.NEGATIVE, "Checkout is blocked with an inventory message"),
    ("Empty cart checkout boundary", TestCategory.BOUNDARY, "Checkout is unavailable when the cart is empty"),
    ("Order confirmation is shown", TestCategory.POSITIVE, "A confirmation reference is displayed"),
    ("Invalid payment is declined", TestCategory.NEGATIVE, "The order is not placed and a safe error is shown"),
    ("Payment amount precision", TestCategory.BOUNDARY, "Currency precision is preserved at the boundary"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local-service-owner", action="store_true", help="Use an inactive local demo seed identity")
    parser.add_argument("--portfolio-service-owner", action="store_true", help="Seed an inactive hosted demo identity")
    args = parser.parse_args()
    settings = get_settings()
    if not settings.demo_enabled:
        raise SystemExit("Demo seeding requires DEMO_ENABLED=true in the local environment.")
    with SessionLocal() as db:
        project = db.scalar(select(Project).where(Project.slug == settings.demo_project_slug))
        if project is not None:
            if not project.is_demo_visible:
                raise SystemExit(
                    "The configured demo slug already belongs to a non-demo project; refusing to modify it."
                )
            if db.scalar(select(TestSuite.id).where(TestSuite.project_id == project.id)):
                print("Demo project already has seeded suites; no changes made.")
                return
        else:
            project = Project(
                name="Sample E-Commerce (Demo)",
                slug=settings.demo_project_slug,
                description="Synthetic recruiter walkthrough data; no external systems are contacted.",
                is_demo_visible=True,
                status=ProjectStatus.ACTIVE,
            )
            db.add(project)
            db.flush()
        owner = db.scalar(select(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True)).limit(1))
        if owner is None:
            local_owner = (
                args.local_service_owner
                and settings.app_env == "development"
                and settings.postgres_host in ("127.0.0.1", "localhost")
            )
            portfolio_owner = (
                args.portfolio_service_owner
                and settings.app_env == "production"
                and not settings.worker_execution_enabled
                and bool(settings.public_origin)
            )
            if not (local_owner or portfolio_owner):
                raise SystemExit("Create an administrator before seeding demo data.")
            email = "demo-seed@qualityops.invalid"
            owner = db.scalar(select(User).where(User.email == email))
            if owner is None:
                owner = User(
                    email=email,
                    full_name="Demo seed service",
                    role=UserRole.VIEWER,
                    is_active=False,
                    password_hash=hash_password(secrets.token_urlsafe(48)),
                )
                db.add(owner)
                db.flush()
            elif owner.is_active or owner.role != UserRole.VIEWER:
                raise SystemExit("Local demo seed identity already exists with incompatible permissions.")
        environment = TestEnvironment(
            project_id=project.id,
            name="Controlled local demo",
            environment_type=EnvironmentType.LOCAL,
            base_url="http://127.0.0.1:8200",
            is_active=True,
        )
        db.add(environment)
        db.flush()
        suite_names = (
            "Example Login Testing",
            "Example Shopping Cart",
            "Example Checkout",
        )
        suites = {}
        for name in suite_names:
            suite = TestSuite(
                project_id=project.id,
                name=name,
                description="Synthetic demonstration specifications; no real systems are contacted.",
                status=SuiteStatus.ACTIVE,
                created_by=owner.id,
            )
            db.add(suite)
            suites[name] = suite
        db.flush()
        cases = []
        for index, (title, category, expected) in enumerate(SCENARIOS):
            case = TestCase(
                project_id=project.id,
                title=title,
                description="Demonstration specification only; it does not execute code or network requests.",
                preconditions="Synthetic demo account and local sample data are available.",
                steps=[{"action": "Review the described scenario", "expected": expected}],
                expected_result=expected,
                priority=TestPriority.MEDIUM,
                test_type=category,
                categories=[category.value],
                automation_type=AutomationType.MANUAL,
                status=TestCaseStatus.ACTIVE,
                created_by=owner.id,
            )
            db.add(case)
            cases.append((case, category, index))
        db.flush()
        suite_order = {name: 0 for name in suite_names}
        for case, _category, _ in cases:
            if case.title in {"Customer can sign in", "Invalid password is rejected"}:
                suite_name = suite_names[0]
            elif case.title.startswith(("Cart", "Unavailable item", "Empty cart")):
                suite_name = suite_names[1]
            else:
                suite_name = suite_names[2]
            db.add(
                TestSuiteCase(
                    project_id=project.id,
                    suite_id=suites[suite_name].id,
                    test_case_id=case.id,
                    execution_order=suite_order[suite_name],
                )
            )
            suite_order[suite_name] += 1
        plan = TestPlan(
            project_id=project.id,
            name="Sample Release Test Plan",
            description="Synthetic demonstration plan.",
            status=PlanStatus.ACTIVE,
            start_date=datetime.now(UTC).date(),
            end_date=(datetime.now(UTC) + timedelta(days=7)).date(),
            created_by=owner.id,
        )
        db.add(plan)
        db.flush()
        for order, name in enumerate(suite_names):
            db.add(TestPlanSuite(project_id=project.id, plan_id=plan.id, suite_id=suites[name].id, suite_order=order))
        # Demo history is marked synthetic and snapshots the case content as it existed.
        run = TestRun(
            project_id=project.id,
            suite_id=suites[suite_names[0]].id,
            environment_id=environment.id,
            triggered_by=owner.id,
            status=RunStatus.COMPLETED,
            source=RunSource.SYNTHETIC,
            started_at=datetime.now(UTC) - timedelta(minutes=1),
            completed_at=datetime.now(UTC),
        )
        db.add(run)
        db.flush()
        for case, category, index in cases:
            if index != 0 or category != TestCategory.POSITIVE:
                continue
            db.add(
                TestResult(
                    test_run_id=run.id,
                    test_case_id=case.id,
                    test_case_version=case.version,
                    test_case_snapshot={
                        "title": case.title,
                        "expected_result": case.expected_result,
                        "synthetic": True,
                    },
                    status=ResultStatus.PASSED,
                    expected_result=case.expected_result,
                    actual_result="Synthetic sample result",
                    duration_ms=120,
                )
            )
        db.commit()
        print("Synthetic demo project, suites, cases, plan, and clearly marked sample history created.")


if __name__ == "__main__":
    main()

"""Trusted local-only persistence adapter; never exposed as an HTTP execution API."""

import argparse
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from argon2 import PasswordHasher
from backend.app.db.session import SessionLocal
from backend.app.models import (
    ApiTestConfiguration,
    AutomationType,
    DataQualityResult,
    DataQualityRule,
    EnvironmentType,
    Project,
    ProjectStatus,
    ResultStatus,
    RunSource,
    RunStatus,
    TestArtifact,
    TestCase,
    TestCaseStatus,
    TestCategory,
    TestEnvironment,
    TestPriority,
    TestResult,
    TestRun,
    TestSuite,
    TestSuiteCase,
    User,
    UserRole,
)
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[1]
BASE_URLS = {"http://127.0.0.1:8200", "http://localhost:8200"}
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~-]+")


def _clean(value: str | None) -> str | None:
    if not value:
        return value
    value = BEARER_RE.sub("Bearer [REDACTED]", value)
    value = EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    value = re.sub(r"(?i)(password|token|cookie|secret)\s*[:=]\s*[^\s,;]+", r"\1=[REDACTED]", value)
    return value[:500]


def _outcome_status(status: str) -> ResultStatus:
    try:
        return ResultStatus(status)
    except ValueError:
        return ResultStatus.ERROR


def _run_status(records: list[dict]) -> RunStatus:
    states = {row.get("status", "ERROR").upper() for row in records}
    if "ERROR" in states:
        return RunStatus.ERROR
    if "FAILED" in states:
        return RunStatus.FAILED
    if states and states <= {"SKIPPED"}:
        return RunStatus.SKIPPED
    return RunStatus.PASSED


def _scenario_records(report: dict) -> tuple[str, list[dict], float]:
    engine_type = str(report.get("engine", "")).upper()
    if engine_type in {"API", "UI"}:
        rows = report.get("scenarios")
        if not isinstance(rows, list):
            raise ValueError("Automation report has no scenario array")
        return engine_type, rows, float(report.get("duration_seconds", 0))
    if engine_type == "REGRESSION" and "intentional_defect" in report:
        rows = [
            {
                "scenario": "coupon defect expected failure captured",
                "status": "PASSED" if report["intentional_defect"]["detected"] else "FAILED",
                "expected": report["expected_total"],
                "actual": report["intentional_defect"]["observed_total"],
                "duration_seconds": float(report.get("duration_ms", 0)) / 2000,
            },
            {
                "scenario": "corrected coupon checkout passed",
                "status": "PASSED" if report["corrected_implementation"]["passed"] else "FAILED",
                "expected": report["expected_total"],
                "actual": report["corrected_implementation"]["observed_total"],
                "duration_seconds": float(report.get("duration_ms", 0)) / 2000,
            },
        ]
        return engine_type, rows, float(report.get("duration_ms", 0)) / 1000
    if report.get("rule_count") and isinstance(report.get("results"), list):
        rows = []
        for result in report["results"]:
            rows.append(
                {
                    "scenario": result["rule_id"],
                    "status": "FAILED" if result["failed_records"] else "PASSED",
                    "duration_seconds": result.get("duration_ms", 0) / 1000,
                    "expected": "Zero failed records",
                    "actual": f"{result['failed_records']} failed of {result['records_checked']} checked",
                    "failure": result.get("rule_name") if result["failed_records"] else None,
                    "dq": result,
                }
            )
        return "DATABASE", rows, float(report.get("duration_ms", 0)) / 1000
    raise ValueError("Unsupported local engine report")


def _tracking_objects(db: Session, engine_type: str, rows: list[dict]):
    runner = db.scalar(select(User).where(User.email == "qualityshop.runner@qualityops.local"))
    if runner is None:
        runner = User(
            full_name="QualityShop Local Runner (inactive)",
            email="qualityshop.runner@qualityops.local",
            password_hash=PasswordHasher().hash(uuid.uuid4().hex),
            role=UserRole.VIEWER,
            is_active=False,
        )
        db.add(runner)
        db.flush()
    project = db.scalar(select(Project).where(Project.slug == "qualityshop-local-automation"))
    if project is None:
        project = Project(
            name="QualityShop Local Automation",
            slug="qualityshop-local-automation",
            description="Controlled localhost-only Stage 3 verification. Not recruiter-visible.",
            status=ProjectStatus.ACTIVE,
            is_demo_visible=False,
        )
        db.add(project)
        db.flush()
    environment = db.scalar(
        select(TestEnvironment).where(
            TestEnvironment.project_id == project.id, TestEnvironment.name == "QualityShop localhost"
        )
    )
    if environment is None:
        environment = TestEnvironment(
            project_id=project.id,
            name="QualityShop localhost",
            environment_type=EnvironmentType.LOCAL,
            base_url="http://127.0.0.1:8200",
            is_active=True,
        )
        db.add(environment)
        db.flush()
    target = db.scalar(
        select(ApiTestConfiguration).where(
            ApiTestConfiguration.project_id == project.id,
            ApiTestConfiguration.name == "QualityShop controlled HTTP target",
        )
    )
    if target is None:
        target = ApiTestConfiguration(
            project_id=project.id,
            name="QualityShop controlled HTTP target",
            base_url="http://127.0.0.1:8200",
            is_enabled=True,
        )
        db.add(target)
    suite_name = {
        "API": "QualityShop API Automation",
        "UI": "QualityShop Browser Automation",
        "DATABASE": "QualityShop Data Quality",
        "REGRESSION": "QualityShop Controlled Defect Demonstration",
    }.get(engine_type)
    if suite_name is None:
        raise ValueError("Engine is not in the supported local allowlist")
    suite = db.scalar(select(TestSuite).where(TestSuite.project_id == project.id, TestSuite.name == suite_name))
    if suite is None:
        suite = TestSuite(
            project_id=project.id,
            name=suite_name,
            description=f"Actual {engine_type} evidence from controlled QualityShop runs.",
            created_by=runner.id,
        )
        db.add(suite)
        db.flush()
    case_map = {}
    current_order = db.scalar(
        select(TestSuiteCase.execution_order)
        .where(TestSuiteCase.suite_id == suite.id)
        .order_by(TestSuiteCase.execution_order.desc())
        .limit(1)
    )
    current_order = -1 if current_order is None else current_order
    for row in rows:
        key = str(row.get("scenario", "unknown"))[:160]
        title = re.sub(r"\s+", " ", key).strip()
        case = db.scalar(select(TestCase).where(TestCase.project_id == project.id, TestCase.title == title))
        if case is None:
            category = (
                TestCategory.NEGATIVE if "invalid" in key.lower() or "reject" in key.lower() else TestCategory.POSITIVE
            )
            case = TestCase(
                project_id=project.id,
                title=title or f"{engine_type} scenario",
                description="Generated from inert test metadata; no executable steps are stored.",
                steps=[{"step": "Execute trusted local automation scenario"}],
                expected_result="Scenario result is captured and reconciled.",
                priority=TestPriority.MEDIUM,
                test_type=category,
                categories=[category.value],
                automation_type=AutomationType(
                    "API"
                    if engine_type == "REGRESSION"
                    else engine_type
                    if engine_type in {"API", "UI", "DATABASE"}
                    else "MANUAL"
                ),
                status=TestCaseStatus.ACTIVE,
                created_by=runner.id,
            )
            db.add(case)
            db.flush()
        case_map[key] = case
        link = db.scalar(
            select(TestSuiteCase).where(TestSuiteCase.suite_id == suite.id, TestSuiteCase.test_case_id == case.id)
        )
        if link is None:
            current_order += 1
            db.add(
                TestSuiteCase(
                    project_id=project.id, suite_id=suite.id, test_case_id=case.id, execution_order=current_order
                )
            )
    db.flush()
    return runner, project, environment, suite, case_map


def _artifact_path(value: str | None) -> Path | None:
    if not value:
        return None
    candidate = (ROOT / value).resolve()
    artifacts = (ROOT / "artifacts").resolve()
    if not candidate.is_relative_to(artifacts) or not candidate.is_file():
        return None
    return candidate


def persist_report(report: dict, session_factory: sessionmaker = SessionLocal) -> dict:
    engine_type, rows, duration_seconds = _scenario_records(report)
    if engine_type not in {"API", "UI", "DATABASE", "REGRESSION"}:
        raise ValueError("Only API, UI, DATABASE, and controlled REGRESSION reports are accepted")
    if engine_type in {"API", "UI"}:
        for row in rows:
            endpoint = row.get("target")
            if endpoint and endpoint not in BASE_URLS:
                raise ValueError("Refusing to persist a report for an unapproved target")
    started_at = datetime.now(UTC) - timedelta(seconds=max(duration_seconds, 0))
    with session_factory.begin() as db:
        runner, project, environment, suite, cases = _tracking_objects(db, engine_type, rows)
        run = TestRun(
            project_id=project.id,
            suite_id=suite.id,
            environment_id=environment.id,
            triggered_by=runner.id,
            status=RunStatus.RUNNING,
            source=RunSource.EXECUTION,
            started_at=started_at,
            engine_type=engine_type,
            execution_origin="LOCAL_CLI",
        )
        db.add(run)
        db.flush()
        failures = 0
        for row in rows:
            key = str(row.get("scenario", "unknown"))[:160]
            case = cases[key]
            status_text = "FAILED" if row.get("dq", {}).get("failed_records", 0) else row.get("status", "ERROR").upper()
            status = _outcome_status(status_text)
            failures += status in {ResultStatus.FAILED, ResultStatus.ERROR}
            seconds = float(row.get("duration_seconds", 0))
            duration_ms = max(0, int(seconds * 1000))
            error_text = (
                _clean(row.get("failure"))
                if status in {ResultStatus.FAILED, ResultStatus.ERROR, ResultStatus.BLOCKED}
                else None
            )
            actual = _clean(row.get("actual") or row.get("status")) or "No execution result"
            result = TestResult(
                test_run_id=run.id,
                test_case_id=case.id,
                test_case_version=case.version,
                test_case_snapshot={
                    "title": case.title,
                    "description": case.description,
                    "expected_result": case.expected_result,
                },
                status=status,
                expected_result=_clean(row.get("expected"))
                or "Controlled scenario completes and validates its assertions.",
                actual_result=_clean(row.get("actual")) or actual,
                duration_ms=duration_ms,
                error_message=error_text,
                failure_category=(
                    "ASSERTION"
                    if status == ResultStatus.FAILED
                    else "INFRASTRUCTURE"
                    if status == ResultStatus.ERROR
                    else None
                ),
            )
            db.add(result)
            db.flush()
            artifact_refs = []
            artifact = _artifact_path(row.get("evidence"))
            for value, kind in ((artifact, "SCREENSHOT"), (_artifact_path(row.get("trace")), "TRACE")):
                if value:
                    relative = value.relative_to(ROOT).as_posix()
                    artifact_refs.append(relative)
                    db.add(
                        TestArtifact(
                            test_run_id=run.id,
                            test_result_id=result.id,
                            kind=kind,
                            storage_path=relative,
                            sha256=hashlib.sha256(value.read_bytes()).hexdigest(),
                            size_bytes=value.stat().st_size,
                        )
                    )
            result.artifact_refs = artifact_refs
            dq = row.get("dq")
            if dq:
                rule_id = str(dq["rule_id"])
                db.merge(
                    DataQualityRule(
                        rule_id=rule_id,
                        name=str(dq["rule_name"]),
                        severity=str(dq["severity"]),
                        description=f"Predefined PostgreSQL validation rule {rule_id}.",
                    )
                )
                db.flush()
                db.add(
                    DataQualityResult(
                        rule_id=rule_id,
                        test_run_id=run.id,
                        test_result_id=result.id,
                        status=status.value,
                        records_checked=dq["records_checked"],
                        failed_records=dq["failed_records"],
                        passed_records=dq["passed_records"],
                        failure_percent=Decimal(str(dq["failure_percent"])),
                        sanitized_evidence={
                            "sample_evidence": dq.get("sample_evidence", [])[:5],
                            "source_type": report.get("source_type", "OPERATIONAL"),
                        },
                        duration_ms=max(0, int(float(dq.get("duration_ms", 0)))),
                    )
                )
        run.status = _run_status(
            [
                {"status": "FAILED" if row.get("dq", {}).get("failed_records", 0) else row.get("status", "ERROR")}
                for row in rows
            ]
        )
        run.completed_at = datetime.now(UTC)
        run.duration_ms = max(0, int(duration_seconds * 1000))
    return {
        "run_id": str(run.id),
        "project_id": str(project.id),
        "engine_type": engine_type,
        "scenarios": len(rows),
        "failed": int(failures),
        "status": run.status.value,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    path = args.report.resolve(strict=True)
    if not path.is_relative_to((ROOT / "reports").resolve()):
        raise SystemExit("Only reports generated inside this repository may be persisted")
    report = json.loads(path.read_text(encoding="utf-8"))
    result = persist_report(report)
    print(
        f"Persisted {result['scenarios']} {result['engine_type']} results as run {result['run_id']} ({result['status']})."
    )


if __name__ == "__main__":
    main()

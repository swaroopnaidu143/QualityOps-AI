"""Allowlisted runner adapter. Only sanitized structured results leave this process."""

import json
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from backend.app.models.execution import Runner


def observation(scenario, status, expected, actual, category=None, duration_ms=None):
    return dict(
        scenario=scenario, status=status, expected=expected, actual=actual, category=category, duration_ms=duration_ms
    )


class ScenarioResults:
    def __init__(self):
        self.rows = {}

    def pytest_runtest_logreport(self, report):
        if report.when == "teardown" and report.passed and report.nodeid in self.rows:
            properties = dict(report.user_properties)
            self.rows[report.nodeid]["evidence"] = [
                properties[key] for key in ("evidence", "trace") if key in properties
            ]
            return
        if report.when != "call" and report.passed:
            return
        if report.nodeid in self.rows and report.skipped:
            return
        category = None
        status = report.outcome.upper()
        if report.failed:
            category = getattr(report, "qualityops_category", "INFRASTRUCTURE")
            status = "FAILED" if category == "ASSERTION" else "ERROR"
        self.rows[report.nodeid] = observation(
            report.nodeid,
            status,
            "Scenario meets its assertions",
            status,
            category,
            round(report.duration * 1000),
        )


def pytest_results(runner):
    import pytest

    from backend.app.workers.runner_hooks import AssertionClassifier

    results = ScenarioResults()
    directory = "automation/api" if runner == Runner.API else "automation/playwright"
    code = pytest.main(["-q", directory, "-p", "no:automation.reporting"], plugins=[results, AssertionClassifier()])
    if code not in (pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED):
        raise RuntimeError("Test suite did not execute")
    if not results.rows:
        raise RuntimeError("No scenario results")
    return list(results.rows.values())


def run(runner):
    if runner == Runner.PERFORMANCE:
        from backend.app.schemas.performance import PerformanceStats

        measured = subprocess.run(
            [sys.executable, "-m", "automation.performance"],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        stats = PerformanceStats.model_validate_json(measured.stdout)
        row = observation(
            stats.profile,
            "FAILED" if stats.errors else "PASSED",
            "Zero request errors",
            f"{stats.errors} errors across {stats.requests} requests",
            "PERFORMANCE" if stats.errors else None,
            round(stats.duration_seconds * 1000),
        )
        return [{**row, "performance": stats.model_dump()}]
    if runner in (Runner.API, Runner.BROWSER):
        return pytest_results(runner)
    if runner == Runner.DATABASE:
        from automation.data_quality.checks import run_quality_checks

        return [
            observation(
                row["rule_id"],
                "FAILED" if row["failed_records"] else "PASSED",
                "Zero violations",
                f"{row['failed_records']} of {row['records_checked']} records",
                "DATA_QUALITY" if row["failed_records"] else None,
                round(row["duration_ms"]),
            )
            for row in run_quality_checks(persist=False)["results"]
        ]
    from automation.defect.demo import _checkout

    actual = _checkout(runner == Runner.CHECKOUT_DEFECT)
    passed = actual == Decimal("800.00")
    return [
        observation(
            "checkout_coupon_total",
            "PASSED" if passed else "FAILED",
            "800.00",
            str(actual),
            None if passed else "ASSERTION",
        )
    ]


def main():
    import fcntl

    import httpx
    from automation.target import TARGET
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    from backend.app.services.executions import ARTIFACT_ROOT

    runner, target = Runner(sys.argv[1]), Path(sys.argv[2])
    if runner == Runner.DATABASE:
        os.environ["QUALITYSHOP_POSTGRES_DB"] = os.environ["QUALITYSHOP_HISTORY_DB"]
    from sample_app.database import ShopSession

    # Shared lock serializes shop fixtures across both workers, including after a lease expires.
    with (ARTIFACT_ROOT / ".qualityshop.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 75
        try:
            with ShopSession() as db:
                db.execute(text("SELECT 1"))
            if runner in (Runner.API, Runner.BROWSER, Runner.PERFORMANCE):
                response = httpx.get(f"{TARGET}/health", timeout=4, trust_env=False)
                if response.status_code >= 500:
                    return 75
                if response.json() != {"status": "ok", "service": "QualityShop"}:
                    raise RuntimeError("Unexpected controlled target")
            target.write_text(json.dumps(run(runner)), encoding="utf-8")
        except (OperationalError, httpx.TransportError):
            return 75
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Exercise the worker supervision and safe runner adapters independently of Linux Docker."""

import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.app.models.execution import Runner
from backend.app.workers import dispatch, runner, tasks
from backend.app.workers.celery_app import BROWSER_QUEUE, GENERAL_QUEUE, queue_for


@pytest.mark.parametrize(("kind", "queue"), [(Runner.BROWSER, BROWSER_QUEUE), (Runner.API, GENERAL_QUEUE)])
def test_queue_mapping(kind, queue):
    assert queue_for(kind) == queue


@pytest.mark.parametrize(("returncode", "state"), [(0, "RESULTS"), (75, "TRANSIENT"), (1, "ERROR")])
def test_supervisor_reports_process_exit(monkeypatch, returncode, state):
    child = Mock(returncode=returncode, poll=Mock(return_value=returncode))
    start = Mock(return_value=child)
    monkeypatch.setattr(tasks.subprocess, "Popen", start)
    assert tasks.supervise(uuid.uuid4(), uuid.uuid4(), Runner.API, 5, Path("output")) == state
    argv = start.call_args.args[0]
    assert argv[1:4] == ["-m", "backend.app.workers.runner", Runner.API]
    assert start.call_args.kwargs["start_new_session"]


@pytest.mark.parametrize("outcome", ["CANCELLED", "LOST", "TIMED_OUT"])
def test_supervisor_stops_child_on_cancel_lease_loss_or_timeout(monkeypatch, outcome):
    child = Mock(poll=Mock(return_value=None))
    monkeypatch.setattr(tasks.subprocess, "Popen", Mock(return_value=child))
    monkeypatch.setattr(tasks, "renew", Mock(return_value=outcome))
    monkeypatch.setattr(tasks.time, "monotonic", Mock(side_effect=[0, 6] if outcome == "TIMED_OUT" else [0, 1]))
    stop = Mock()
    monkeypatch.setattr(tasks, "stop_process", stop)
    assert tasks.supervise(uuid.uuid4(), uuid.uuid4(), Runner.API, 5, Path("output")) == outcome
    stop.assert_called_once_with(child)


@pytest.mark.parametrize(("observed", "status"), [("800.00", "PASSED"), ("900.00", "FAILED")])
def test_checkout_adapter_keeps_actual_value_and_classifies_assertion(monkeypatch, observed, status):
    from decimal import Decimal

    from automation.defect import demo

    checkout = Mock(return_value=Decimal(observed))
    monkeypatch.setattr(demo, "_checkout", checkout)
    assert runner.run(Runner.CHECKOUT_DEFECT) == [
        runner.observation(
            "checkout_coupon_total", status, "800.00", observed, "ASSERTION" if status == "FAILED" else None
        )
    ]
    checkout.assert_called_once_with(True)


def test_database_runner_preserves_findings_without_defect_category(monkeypatch):
    from automation.data_quality import checks

    quality_check = Mock(
        return_value={
            "results": [
                {"rule_id": "historical", "failed_records": 5, "records_checked": 100, "duration_ms": 2},
                {"rule_id": "subtotal", "failed_records": 0, "records_checked": 3, "duration_ms": 1},
            ]
        }
    )
    monkeypatch.setattr(checks, "run_quality_checks", quality_check)
    failed, passed = runner.run(Runner.DATABASE)
    quality_check.assert_called_once_with(persist=False)
    assert failed["category"] == "DATA_QUALITY" and failed["actual"] == "5 of 100 records"
    assert passed["status"] == "PASSED"


def test_pytest_collector_omits_exception_data_and_collects_evidence():
    collector = runner.ScenarioResults()
    collector.pytest_runtest_logreport(
        SimpleNamespace(
            when="call",
            passed=False,
            failed=True,
            skipped=False,
            outcome="failed",
            duration=0.3,
            nodeid="controlled",
            qualityops_category="ASSERTION",
            longrepr="unneeded sensitive raw failure",
        )
    )
    collector.pytest_runtest_logreport(
        SimpleNamespace(
            when="teardown",
            passed=True,
            nodeid="controlled",
            user_properties=[("evidence", "ui-example.png")],
        )
    )
    assert collector.rows["controlled"] == {
        "scenario": "controlled",
        "status": "FAILED",
        "expected": "Scenario meets its assertions",
        "actual": "FAILED",
        "category": "ASSERTION",
        "duration_ms": 300,
        "evidence": ["ui-example.png"],
    }


def test_dispatch_leaves_database_record_reserved_when_broker_send_fails(monkeypatch):
    from datetime import timedelta

    from backend.app.services.executions import now

    job = SimpleNamespace(id=uuid.uuid4(), attempts=1, runner=Runner.API, dispatch_after=now())
    session = Mock()
    session.scalars.side_effect = [[], [job]]
    factory = Mock()
    factory.begin.return_value.__enter__ = Mock(return_value=session)
    factory.begin.return_value.__exit__ = Mock(return_value=False)
    send = Mock(side_effect=ConnectionError)
    monkeypatch.setattr(dispatch, "SessionLocal", factory)
    monkeypatch.setattr(dispatch.app, "send_task", send)
    dispatch.dispatch_once()
    send.assert_called_once_with(dispatch.TASK_NAME, args=[str(job.id), 1], queue=GENERAL_QUEUE, retry=False)
    assert job.dispatch_after > now() + timedelta(seconds=20)

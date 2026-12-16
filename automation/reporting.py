"""Sanitized per-run JSON, CSV and escaped HTML execution reports."""

import csv
import html
import json
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_RESULTS = []


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        properties = dict(getattr(item, "user_properties", []))
        _RESULTS.append(
            {
                "scenario": item.nodeid,
                "status": report.outcome.upper(),
                "duration_seconds": round(report.duration, 6),
                "response_duration_ms": properties.get("response_duration_ms"),
                "evidence": properties.get("evidence"),
                "failure": (
                    report.longrepr.reprcrash.message[:500]
                    if report.failed and hasattr(report.longrepr, "reprcrash")
                    else None
                ),
            }
        )


def pytest_sessionfinish(session, exitstatus):
    if not _RESULTS:
        return
    nodeids = [row["scenario"].replace("\\", "/") for row in _RESULTS]
    if any("automation/playwright/" in nodeid for nodeid in nodeids):
        flavor = "ui"
    elif any("automation/data_quality/" in nodeid for nodeid in nodeids):
        flavor = "database"
    elif any("automation/api/" in nodeid for nodeid in nodeids):
        flavor = "api"
    else:
        flavor = "regression"
    folder = ROOT / "reports" / flavor
    folder.mkdir(parents=True, exist_ok=True)
    started = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = [{k: v for k, v in row.items()} for row in _RESULTS]
    counts = {
        state.lower(): sum(x["status"] == state for x in safe) for state in ("PASSED", "FAILED", "SKIPPED", "ERROR")
    }
    counts["total"] = len(safe)
    durations = [x["duration_seconds"] for x in safe]
    report = {
        "run_id": started,
        "engine": flavor.upper(),
        "generated_at": datetime.now().astimezone().isoformat(),
        "summary": counts,
        "duration_seconds": round(sum(durations), 3),
        "scenarios": safe,
    }
    json_path = folder / f"{flavor}-{started}.json"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (folder / f"{flavor}-{started}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=("scenario", "status", "duration_seconds", "response_duration_ms", "evidence", "failure")
        )
        writer.writeheader()
        for row in safe:
            writer.writerow({key: _csv_safe(row.get(key)) for key in writer.fieldnames})
    body = "".join(
        f"<tr><td>{html.escape(x['scenario'])}</td><td>{html.escape(x['status'])}</td><td>{x['duration_seconds']}</td><td>{html.escape(str(x.get('evidence') or ''))}</td></tr>"
        for x in safe
    )
    document = f"<!doctype html><meta charset='utf-8'><title>{flavor.upper()} report</title><h1>{flavor.upper()} automation report</h1><p>Scenarios: {counts['total']} · Passed: {counts['passed']} · Failed: {counts['failed']} · Skipped: {counts['skipped']} · Errors: {counts['error']} · Duration: {report['duration_seconds']} seconds</p><table><thead><tr><th>Scenario</th><th>Status</th><th>Duration seconds</th><th>Evidence</th></tr></thead><tbody>{body}</tbody></table>"
    (folder / f"{flavor}-{started}.html").write_text(document, encoding="utf-8")


def _csv_safe(value):
    if value is None:
        return ""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text

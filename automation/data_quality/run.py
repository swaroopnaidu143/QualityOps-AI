"""Run the fixed QualityShop PostgreSQL validation catalog and save reports."""

import csv
import html
import json
import uuid
from datetime import datetime
from pathlib import Path

from automation.data_quality.checks import run_quality_checks
from automation.persist_results import persist_report


def main() -> None:
    report = run_quality_checks()
    root = Path(__file__).resolve().parents[2]
    out = root / "reports" / "data-quality"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"qualityshop-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    (out / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    fields = (
        "rule_id",
        "rule_name",
        "severity",
        "records_checked",
        "failed_records",
        "passed_records",
        "failure_percent",
        "duration_ms",
    )
    with (out / f"{stem}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row[key] for key in fields} for row in report["results"])
    rows = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(row[key]))}</td>" for key in fields) + "</tr>"
        for row in report["results"]
    )
    page = f"<!doctype html><meta charset='utf-8'><title>Data quality report</title><h1>QualityShop data quality</h1><p>Run {html.escape(report['run_id'])}; {report['rule_count']} rules; {report['duration_ms']} ms</p><table><thead><tr>{''.join(f'<th>{html.escape(x)}</th>' for x in fields)}</tr></thead><tbody>{rows}</tbody></table>"
    (out / f"{stem}.html").write_text(page, encoding="utf-8")
    persisted = persist_report(report)
    print(f"Data quality report saved: {out / (stem + '.html')} ({report['rule_count']} checks)")
    print(
        f"Persisted {persisted['scenarios']} data-quality results as run {persisted['run_id']} ({persisted['status']})."
    )


if __name__ == "__main__":
    main()

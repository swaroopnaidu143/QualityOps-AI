"""Deterministic evaluation and provider boundary checks."""

from unittest.mock import MagicMock

import httpx
import pytest

from backend.app.ai.insights import Analysis, Suggestions, complete, describe, offline_analysis, offline_scenarios
from backend.app.core.config import Settings
from backend.app.schemas.performance import PerformanceStats


@pytest.mark.parametrize(
    ("requirement", "expected"),
    [
        ("After login, registered users can complete checkout with a discount.", "sign-in, checkout"),
        ("Search the catalog and filter by stock availability.", "inventory, search"),
        ("A CSV import checks the schema of each record.", "data validation"),
        ("Complete an approval.", "general workflow"),
    ],
)
def test_offline_requirements_produce_four_distinct_categories(requirement, expected):
    subject = describe(requirement)
    assert subject == expected
    generated = offline_scenarios(subject)
    assert {row.category for row in generated.scenarios} == {"POSITIVE", "NEGATIVE", "BOUNDARY", "REGRESSION"}
    assert generated == offline_scenarios(subject)
    assert all(row.steps and row.expected_result for row in generated.scenarios)


@pytest.mark.parametrize("category", ["ASSERTION", "INFRASTRUCTURE", "DATA_QUALITY", "UNKNOWN"])
def test_offline_failure_hypotheses_are_labeled_and_actionable(category):
    result = offline_analysis(category)
    assert result.classification == category
    assert result.summary and result.hypothesis and result.remediation
    assert result == offline_analysis(category)


def test_provider_refuses_context_outside_controlled_terms():
    settings = Settings(_env_file=None, AI_ENABLED=True, AI_PROVIDER="openai", AI_API_KEY="test-only")
    with pytest.raises(ValueError, match="controlled vocabulary"):
        complete(
            settings,
            "scenarios",
            "checkout, synthetic-secret-sentinel",
            lambda: offline_scenarios("checkout"),
            Suggestions,
        )


def test_provider_request_sends_only_controlled_topic_and_rejects_invalid_output(monkeypatch):
    from backend.app.ai import insights

    settings = Settings(_env_file=None, AI_ENABLED=True, AI_PROVIDER="openai", AI_API_KEY="test-only")
    underlying = MagicMock()
    underlying.__enter__.return_value = underlying
    underlying.post.return_value = httpx.Response(
        200,
        json={"choices": [{"message": {"content": "{}"}}]},
        request=httpx.Request("POST", insights.PROVIDERS["openai"]),
    )
    monkeypatch.setattr(insights.httpx, "Client", MagicMock(return_value=underlying))
    topic = describe("checkout for synthetic-private-email@example.invalid")
    completion = complete(settings, "scenarios", topic, lambda: offline_scenarios(topic), Suggestions)
    assert completion.provider == "offline" and completion.fallback
    url = underlying.post.call_args.args[0]
    payload = underlying.post.call_args.kwargs["json"]
    assert url == insights.PROVIDERS["openai"]
    assert payload["messages"][-1]["content"] == "Controlled topic: checkout"


def test_valid_provider_result_is_labeled_and_not_claimed_offline(monkeypatch):
    from backend.app.ai import insights

    settings = Settings(
        _env_file=None, AI_ENABLED=True, AI_PROVIDER="gemini", AI_MODEL="test-model", AI_API_KEY="test-only"
    )
    underlying = MagicMock()
    underlying.__enter__.return_value = underlying
    underlying.post.return_value = httpx.Response(
        200,
        json={"choices": [{"message": {"content": offline_analysis("ASSERTION").model_dump_json()}}]},
        request=httpx.Request("POST", insights.PROVIDERS["gemini"]),
    )
    monkeypatch.setattr(insights.httpx, "Client", MagicMock(return_value=underlying))
    result = complete(settings, "failure analysis", "ASSERTION", lambda: offline_analysis("ASSERTION"), Analysis)
    assert (result.provider, result.model, result.fallback) == ("gemini", "test-model", False)


def test_performance_schema_rejects_unbounded_users_and_misordered_percentiles():
    from pydantic import ValidationError

    sample = dict(
        profile="qualityshop-read-smoke-v1",
        requests=24,
        errors=0,
        concurrent_users=2,
        duration_seconds=12,
        requests_per_second=2,
        average_ms=10,
        p50_ms=8,
        p95_ms=15,
        p99_ms=18,
        error_rate_percent=0,
        throughput_bytes_per_second=2000,
    )
    assert PerformanceStats.model_validate(sample).requests == 24
    for changes in ({"concurrent_users": 3}, {"p95_ms": 19}, {"errors": 25}):
        with pytest.raises(ValidationError):
            PerformanceStats.model_validate({**sample, **changes})

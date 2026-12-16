"""Structured suggestions. External requests see only predefined descriptors and outcome codes."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, TypeVar

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from backend.app.core.config import Settings

CATEGORIES = ("POSITIVE", "NEGATIVE", "BOUNDARY", "REGRESSION")
FEATURES = {
    "sign-in": r"\b(login|sign.in|authenticate|authentication|credentials)\b",
    "checkout": r"\b(checkout|coupon|discount|subtotal|payment|cart)\b",
    "inventory": r"\b(stock|inventory|quantity|availability)\b",
    "search": r"\b(search|filter|catalog|listing)\b",
    "data validation": r"\b(data|schema|record|import|export|validation)\b",
}
SIGNALS = {
    "ASSERTION": (
        "ASSERTION",
        "The observed outcome did not meet an expected condition.",
        "A business rule or test expectation may have changed.",
        "Compare expected and observed values and reproduce with the controlled fixture.",
    ),
    "INFRASTRUCTURE": (
        "INFRASTRUCTURE",
        "The test runner reported an execution error.",
        "A required service or local test fixture may be unavailable.",
        "Check readiness and worker health before retrying the scenario.",
    ),
    "DATA_QUALITY": (
        "DATA_QUALITY",
        "A database quality rule flagged one or more records.",
        "The check may have detected a historical source anomaly.",
        "Review the rule scope and reconcile against the read-only source snapshot.",
    ),
    "UNKNOWN": (
        "UNKNOWN",
        "The recorded result did not include a recognized failure category.",
        "The available evidence is insufficient to identify a cause.",
        "Review the original scoped run evidence and reproduce with controlled inputs.",
    ),
}
PROVIDERS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}


class Structured(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Step(Structured):
    action: str = Field(min_length=1, max_length=350)
    expected: str = Field(min_length=1, max_length=350)


class Scenario(Structured):
    category: Literal["POSITIVE", "NEGATIVE", "BOUNDARY", "REGRESSION"]
    title: str = Field(min_length=2, max_length=180)
    steps: list[Step] = Field(min_length=1, max_length=8)
    expected_result: str = Field(min_length=1, max_length=600)


class Suggestions(Structured):
    scenarios: list[Scenario] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def all_categories(self):
        if {scenario.category for scenario in self.scenarios} != set(CATEGORIES):
            raise ValueError("Each category is required exactly once")
        return self


class Analysis(Structured):
    classification: Literal["ASSERTION", "INFRASTRUCTURE", "DATA_QUALITY", "UNKNOWN"]
    summary: str = Field(min_length=1, max_length=450)
    hypothesis: str = Field(min_length=1, max_length=450)
    remediation: str = Field(min_length=1, max_length=450)


@dataclass(frozen=True)
class Completion:
    output: dict
    provider: str
    model: str
    fallback: bool = False


def describe(requirement: str) -> str:
    terms = [name for name, pattern in FEATURES.items() if re.search(pattern, requirement, flags=re.I)]
    return ", ".join(terms) or "general workflow"


def offline_scenarios(subject: str) -> Suggestions:
    examples = (
        ("Valid inputs", "Submit known valid synthetic inputs.", "The requested operation succeeds."),
        (
            "Invalid inputs",
            "Submit a fixture with a required value missing.",
            "Validation fails without a partial update.",
        ),
        (
            "Documented boundaries",
            "Try the documented lower and upper limits, plus adjacent invalid inputs.",
            "Supported edges succeed and out-of-range values are rejected.",
        ),
        (
            "Existing behavior",
            "Repeat a previously accepted workflow after the change.",
            "The known outcome and persisted state remain consistent.",
        ),
    )
    return Suggestions(
        scenarios=[
            Scenario(
                category=category,
                title=f"{subject.capitalize()}: {title}",
                steps=[Step(action=step, expected=expected)],
                expected_result=expected,
            )
            for category, (title, step, expected) in zip(CATEGORIES, examples, strict=True)
        ]
    )


def offline_analysis(category: str) -> Analysis:
    classification, summary, hypothesis, remediation = SIGNALS.get(category, SIGNALS["UNKNOWN"])
    return Analysis(classification=classification, summary=summary, hypothesis=hypothesis, remediation=remediation)


Output = TypeVar("Output", bound=Structured)


def complete(
    settings: Settings,
    purpose: Literal["scenarios", "failure analysis"],
    context: str,
    fallback: Callable[[], Output],
    schema: type[Output],
) -> Completion:
    # Only locally derived allowlisted descriptors or categories can enter provider messages.
    allowed = (
        context in SIGNALS
        if purpose == "failure analysis"
        else (context == "general workflow" or all(item in FEATURES for item in context.split(", ")))
    )
    if not allowed:
        raise ValueError("Provider context must come from the controlled vocabulary")
    provider = settings.ai_provider
    key = settings.ai_api_key.get_secret_value()
    if not settings.ai_enabled or provider == "offline" or not key:
        return Completion(fallback().model_dump(), "offline", "rules-v1", provider != "offline")
    payload = {
        "model": settings.ai_model,
        "max_tokens": 1500,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": f"Produce {purpose} for ordinary software QA. Return JSON only. "
                "Use synthetic data, no personal identifiers or executable code. Root-cause claims are hypotheses. "
                f"Follow this schema: {schema.model_json_schema()}",
            },
            {"role": "user", "content": f"Controlled topic: {context}"},
        ],
    }
    with httpx.Client(timeout=settings.ai_timeout_seconds, trust_env=False, follow_redirects=False) as client:
        for attempt in range(2):
            try:
                response = client.post(PROVIDERS[provider], headers={"Authorization": f"Bearer {key}"}, json=payload)
                if response.status_code in {429, 502, 503, 504} and attempt == 0:
                    time.sleep(0.35)
                    continue
                response.raise_for_status()
                if len(response.content) > 65_536:
                    break
                raw = response.json()["choices"][0]["message"]["content"]
                result = schema.model_validate_json(raw)
                return Completion(result.model_dump(), provider, settings.ai_model)
            except httpx.TransportError:
                if attempt == 0:
                    time.sleep(0.35)
                    continue
                break
            except (httpx.HTTPStatusError, ValidationError, ValueError, KeyError, IndexError, TypeError):
                break
    return Completion(fallback().model_dump(), "offline", "rules-v1", True)

"""Test-case schemas treat every step as inert text data."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.app.models.test_case import AutomationType, TestCaseStatus, TestCategory, TestPriority


class TestStep(BaseModel):
    action: str = Field(min_length=1, max_length=2000)
    expected: str | None = Field(default=None, max_length=2000)

    @field_validator("action")
    @classmethod
    def trim_action(cls, value: str) -> str:
        return value.strip()


class TestCaseCreate(BaseModel):
    project_id: uuid.UUID
    title: str = Field(min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=8000)
    preconditions: str | None = Field(default=None, max_length=4000)
    steps: list[TestStep] = Field(min_length=1, max_length=100)
    expected_result: str = Field(min_length=1, max_length=4000)
    priority: TestPriority = TestPriority.MEDIUM
    test_type: TestCategory
    categories: list[TestCategory] = Field(default_factory=list, max_length=6)
    automation_type: AutomationType = AutomationType.MANUAL
    status: TestCaseStatus = TestCaseStatus.DRAFT
    requirement_reference: str | None = Field(default=None, max_length=160)

    @field_validator("title", "expected_result")
    @classmethod
    def trim_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be blank")
        return cleaned

    @field_validator("categories")
    @classmethod
    def unique_categories(cls, value: list[TestCategory]) -> list[TestCategory]:
        if len(set(value)) != len(value):
            raise ValueError("Categories must be unique")
        return value


class TestCaseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=240)
    description: str | None = Field(default=None, max_length=8000)
    preconditions: str | None = Field(default=None, max_length=4000)
    steps: list[TestStep] | None = Field(default=None, min_length=1, max_length=100)
    expected_result: str | None = Field(default=None, min_length=1, max_length=4000)
    priority: TestPriority | None = None
    test_type: TestCategory | None = None
    categories: list[TestCategory] | None = Field(default=None, max_length=6)
    automation_type: AutomationType | None = None
    status: TestCaseStatus | None = None
    requirement_reference: str | None = Field(default=None, max_length=160)

    @field_validator("title", "expected_result")
    @classmethod
    def trim_optional_required(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value cannot be blank")
        return cleaned

    @model_validator(mode="after")
    def reject_empty_update(self):
        if not self.model_fields_set:
            raise ValueError("At least one field must be supplied")
        return self


class TestCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    description: str | None
    preconditions: str | None
    steps: list[dict[str, str | None]]
    expected_result: str
    priority: TestPriority
    test_type: TestCategory
    categories: list[str]
    automation_type: AutomationType
    status: TestCaseStatus
    requirement_reference: str | None
    version: int
    created_by: uuid.UUID
    updated_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class TestCasePage(BaseModel):
    items: list[TestCaseRead]
    total: int
    limit: int
    offset: int

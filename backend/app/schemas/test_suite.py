"""Test suite and association schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.test_suite import SuiteStatus


class TestSuiteCreate(BaseModel):
    project_id: uuid.UUID
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: SuiteStatus = SuiteStatus.DRAFT


class TestSuiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: SuiteStatus | None = None


class TestSuiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    status: SuiteStatus
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TestSuitePage(BaseModel):
    items: list[TestSuiteRead]
    total: int
    limit: int
    offset: int


class AddCaseToSuite(BaseModel):
    test_case_id: uuid.UUID
    execution_order: int = Field(default=0, ge=0)


class SuiteCaseOrderUpdate(BaseModel):
    execution_order: int = Field(ge=0)

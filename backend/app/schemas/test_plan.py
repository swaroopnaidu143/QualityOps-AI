"""Test-plan schemas."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.models.test_plan import PlanStatus


class TestPlanCreate(BaseModel):
    project_id: uuid.UUID
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: PlanStatus = PlanStatus.DRAFT
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class TestPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    status: PlanStatus | None = None
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class TestPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    description: str | None
    status: PlanStatus
    start_date: date | None
    end_date: date | None
    created_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class TestPlanPage(BaseModel):
    items: list[TestPlanRead]
    total: int
    limit: int
    offset: int


class AddSuiteToPlan(BaseModel):
    suite_id: uuid.UUID
    suite_order: int = Field(default=0, ge=0)

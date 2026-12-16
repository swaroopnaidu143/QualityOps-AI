"""Public, non-sensitive health response schemas."""

from pydantic import BaseModel


class HealthRead(BaseModel):
    status: str
    app: str
    version: str


class ReadinessRead(BaseModel):
    status: str
    checks: dict[str, str]

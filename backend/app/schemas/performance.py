"""Schema for measured, bounded Locust runs."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PerformanceStats(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    profile: Literal["qualityshop-read-smoke-v1"]
    requests: int = Field(ge=1)
    errors: int = Field(ge=0)
    concurrent_users: int = Field(ge=1, le=2)
    duration_seconds: float = Field(gt=0, le=30)
    requests_per_second: float = Field(ge=0)
    average_ms: float = Field(ge=0)
    p50_ms: float = Field(ge=0)
    p95_ms: float = Field(ge=0)
    p99_ms: float = Field(ge=0)
    error_rate_percent: float = Field(ge=0, le=100)
    throughput_bytes_per_second: float = Field(ge=0)

    @model_validator(mode="after")
    def consistent(self):
        if self.errors > self.requests or not self.p50_ms <= self.p95_ms <= self.p99_ms:
            raise ValueError("Measurement counters or percentiles are inconsistent")
        return self

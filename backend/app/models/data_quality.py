"""Persisted data quality rule catalog and actual per-run measurements."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base


class DataQualityRule(Base):
    __tablename__ = "data_quality_rules"
    __table_args__ = (CheckConstraint("severity IN ('INFO', 'WARN', 'ERROR', 'CRITICAL')", name="severity_values"),)
    rule_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class DataQualityResult(Base):
    __tablename__ = "data_quality_results"
    __table_args__ = (
        CheckConstraint(
            "records_checked >= 0 AND failed_records >= 0 AND passed_records >= 0", name="counts_nonnegative"
        ),
        CheckConstraint("duration_ms >= 0", name="duration_nonnegative"),
        CheckConstraint("failure_percent BETWEEN 0 AND 100", name="failure_percent_range"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rule_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("data_quality_rules.rule_id", ondelete="RESTRICT"), nullable=False, index=True
    )
    test_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("test_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("test_results.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    records_checked: Mapped[int] = mapped_column(Integer, nullable=False)
    failed_records: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_records: Mapped[int] = mapped_column(Integer, nullable=False)
    failure_percent: Mapped[float] = mapped_column(Numeric(7, 3), nullable=False)
    sanitized_evidence: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

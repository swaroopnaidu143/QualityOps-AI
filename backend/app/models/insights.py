"""Persist reviewed test suggestions, failure hypotheses, and bounded performance measurements."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base


class Insight(Base):
    __tablename__ = "insights"
    __table_args__ = (
        CheckConstraint("kind IN ('TEST_GENERATION', 'FAILURE_ANALYSIS')", name="valid_kind"),
        CheckConstraint("state IN ('PENDING', 'APPROVED', 'RECORDED')", name="valid_state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    result_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("test_results.id"))
    kind: Mapped[str] = mapped_column(String(24))
    provider: Mapped[str] = mapped_column(String(24))
    model: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(12))
    input_context: Mapped[dict] = mapped_column(JSONB)
    output: Mapped[dict] = mapped_column(JSONB)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PerformanceMeasurement(Base):
    __tablename__ = "performance_measurements"

    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("test_runs.id"), primary_key=True)
    profile: Mapped[str] = mapped_column(String(40))
    observed: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

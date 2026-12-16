"""Test plans and suite associations."""

import enum
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class PlanStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"


class TestPlan(Base):
    __test__ = False
    __tablename__ = "test_plans"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_test_plans_project_name"),
        UniqueConstraint("id", "project_id", name="uq_test_plans_id_project"),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL OR end_date >= start_date",
            name="date_range_valid",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[PlanStatus] = mapped_column(
        Enum(
            PlanStatus,
            name="test_plan_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda values: [item.value for item in values],
        ),
        default=PlanStatus.DRAFT,
        nullable=False,
    )
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    suite_links = relationship("TestPlanSuite", cascade="all, delete-orphan")


class TestPlanSuite(Base):
    __tablename__ = "test_plan_suites"
    __table_args__ = (
        UniqueConstraint("plan_id", "suite_id", name="uq_test_plan_suites_plan_suite"),
        UniqueConstraint("plan_id", "suite_order", name="uq_test_plan_suites_plan_order"),
        CheckConstraint("suite_order >= 0", name="suite_order_nonnegative"),
        ForeignKeyConstraint(
            ["plan_id", "project_id"],
            ["test_plans.id", "test_plans.project_id"],
            ondelete="CASCADE",
            name="fk_test_plan_suites_plan_project",
        ),
        ForeignKeyConstraint(
            ["suite_id", "project_id"],
            ["test_suites.id", "test_suites.project_id"],
            ondelete="CASCADE",
            name="fk_test_plan_suites_suite_project",
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    suite_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    suite_order: Mapped[int] = mapped_column(nullable=False, default=0)

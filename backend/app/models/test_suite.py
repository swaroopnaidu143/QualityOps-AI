"""Test suites and ordered case membership."""

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class SuiteStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class TestSuite(Base):
    __test__ = False
    __tablename__ = "test_suites"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_test_suites_project_name"),
        UniqueConstraint("id", "project_id", name="uq_test_suites_id_project"),
        CheckConstraint("length(name) BETWEEN 2 AND 160", name="name_length"),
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
    status: Mapped[SuiteStatus] = mapped_column(
        Enum(
            SuiteStatus,
            name="test_suite_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda values: [item.value for item in values],
        ),
        default=SuiteStatus.DRAFT,
        nullable=False,
    )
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
    case_links = relationship(
        "TestSuiteCase", back_populates="suite", cascade="all, delete-orphan", overlaps="suite_links"
    )


class TestSuiteCase(Base):
    __test__ = False
    __tablename__ = "test_suite_cases"
    __table_args__ = (
        UniqueConstraint("suite_id", "test_case_id", name="uq_test_suite_cases_suite_case"),
        UniqueConstraint("suite_id", "execution_order", name="uq_test_suite_cases_suite_order"),
        ForeignKeyConstraint(
            ["suite_id", "project_id"],
            ["test_suites.id", "test_suites.project_id"],
            ondelete="CASCADE",
            name="fk_test_suite_cases_suite_project",
        ),
        ForeignKeyConstraint(
            ["test_case_id", "project_id"],
            ["test_cases.id", "test_cases.project_id"],
            ondelete="CASCADE",
            name="fk_test_suite_cases_case_project",
        ),
        CheckConstraint("execution_order >= 0", name="execution_order_nonnegative"),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    suite_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    test_case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    execution_order: Mapped[int] = mapped_column(Integer, nullable=False)
    suite = relationship("TestSuite", back_populates="case_links", overlaps="suite_links")

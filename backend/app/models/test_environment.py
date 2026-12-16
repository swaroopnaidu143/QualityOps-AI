"""Controlled target metadata; stored URLs are never contacted automatically."""

import enum
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base

if TYPE_CHECKING:
    from backend.app.models.project import Project


class EnvironmentType(str, enum.Enum):
    LOCAL = "local"
    DEVELOPMENT = "development"
    STAGING = "staging"


class TestEnvironment(Base):
    __test__ = False
    __tablename__ = "test_environments"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_test_environments_project_name"),
        CheckConstraint("length(name) BETWEEN 2 AND 100", name="name_length"),
        CheckConstraint(
            "environment_type IN ('local', 'development', 'staging')", name="type_values"
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    environment_type: Mapped[EnvironmentType] = mapped_column(
        Enum(
            EnvironmentType,
            name="environment_type",
            native_enum=False,
            create_constraint=False,
            values_callable=lambda members: [member.value for member in members],
        ),
        nullable=False,
    )
    base_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
    project: Mapped["Project"] = relationship(back_populates="environments")

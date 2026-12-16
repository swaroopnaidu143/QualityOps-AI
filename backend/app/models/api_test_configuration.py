"""Allowlisted controlled targets; this table is not an execution endpoint."""

import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base


class ApiTestConfiguration(Base):
    __tablename__ = "api_test_configurations"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_api_test_config_project_name"),
        CheckConstraint(
            "base_url IN ('http://127.0.0.1:8200', 'http://localhost:8200')", name="controlled_local_target"
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    allowed_methods: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=lambda: ["GET", "POST", "PUT", "PATCH", "DELETE"]
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

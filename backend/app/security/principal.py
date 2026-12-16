"""Verified request principal; role data always comes from PostgreSQL."""

import uuid
from dataclasses import dataclass

from backend.app.models.user import UserRole


@dataclass(frozen=True)
class Principal:
    session_id: uuid.UUID
    user_id: uuid.UUID | None
    role: UserRole
    is_demo: bool = False
    demo_project_id: uuid.UUID | None = None

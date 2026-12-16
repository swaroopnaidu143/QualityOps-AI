"""Sanitized append-only audit writes."""

import re
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.app.models.audit_log import AuditLog

_SENSITIVE = re.compile(r"(password|token|secret|authorization|cookie|credential|dsn|connection)", re.I)
_ALLOWED = {
    "role",
    "is_active",
    "project_id",
    "changed_fields",
    "reason",
    "identifier_hash",
    "status",
    "source",
    "count",
    "target_user_id",
    "target_project_id",
}


def sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in (metadata or {}).items():
        if _SENSITIVE.search(str(key)) or key not in _ALLOWED:
            continue
        if isinstance(value, str | int | float | bool) or value is None:
            clean[key] = value[:200] if isinstance(value, str) else value
        elif isinstance(value, list):
            clean[key] = [str(item)[:120] for item in value[:50]]
    return clean


def record_audit(
    db: Session,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID | None,
    outcome: str,
    request_id: str | None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action[:80],
        resource_type=resource_type[:80],
        resource_id=resource_id,
        outcome=outcome[:24],
        request_id=request_id,
        sanitized_metadata=sanitize_metadata(metadata),
    )
    db.add(entry)
    db.flush()
    return entry

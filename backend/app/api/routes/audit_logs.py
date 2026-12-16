"""Administrator-only audit history queries."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.audit_log import AuditLog
from backend.app.models.user import UserRole
from backend.app.schemas.audit_log import AuditLogPage
from backend.app.security.dependencies import require_roles
from backend.app.security.principal import Principal
from backend.app.security.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/audit-logs", tags=["audit"])
admin_only = require_roles(UserRole.ADMIN)


@router.get("", response_model=AuditLogPage)
def list_audit_logs(
    request: Request,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    action: str | None = Query(None, max_length=80),
    actor_user_id: uuid.UUID | None = None,
    resource_type: str | None = Query(None, max_length=80),
    since: datetime | None = None,
    until: datetime | None = None,
    principal: Principal = Depends(admin_only),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuditLogPage:
    enforce_rate_limit(
        request,
        settings,
        operation="admin",
        identity=str(principal.user_id),
        limit=settings.admin_rate_limit,
    )
    query = select(AuditLog)
    count = select(func.count()).select_from(AuditLog)
    for condition in (
        AuditLog.action == action if action else None,
        AuditLog.actor_user_id == actor_user_id if actor_user_id else None,
        AuditLog.resource_type == resource_type if resource_type else None,
        AuditLog.created_at >= since if since else None,
        AuditLog.created_at <= until if until else None,
    ):
        if condition is not None:
            query, count = query.where(condition), count.where(condition)
    rows = list(db.scalars(query.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)))
    return AuditLogPage(items=rows, total=db.scalar(count) or 0, limit=limit, offset=offset)

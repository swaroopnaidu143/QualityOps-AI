"""Project-scoped defect lifecycle and immutable history reads."""

import hashlib
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from backend.app.api.routes.executions import Actor, Db, Limit, Offset, project_scope
from backend.app.models.execution import Defect, DefectHistory, DefectStatus, ExecutionJob, Severity
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.test_case import TestCase
from backend.app.models.user import User, UserRole
from backend.app.security.dependencies import ensure_project_access

router = APIRouter(prefix="/defects", tags=["defects"])
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
TRANSITIONS = {
    "OPEN": {"INVESTIGATING", "RESOLVED"},
    "INVESTIGATING": {"RESOLVED"},
    "RESOLVED": {"CLOSED", "REOPENED"},
    "CLOSED": {"REOPENED"},
    "REOPENED": {"INVESTIGATING", "RESOLVED"},
}


class DefectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: uuid.UUID
    test_case_id: uuid.UUID | None = None
    execution_id: uuid.UUID | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    description: ShortText
    expected_result: ShortText | None = None
    actual_result: ShortText | None = None
    reproduction_steps: list[ShortText] = Field(default_factory=list, max_length=20)
    severity: Severity = Severity.MEDIUM
    priority: Severity = Severity.MEDIUM
    assigned_user_id: uuid.UUID | None = None


class DefectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: DefectStatus | None = None
    severity: Severity | None = None
    priority: Severity | None = None
    assigned_user_id: uuid.UUID | None = None


def check_assignee(db, project_id, assignee):
    if assignee is None:
        return
    user = db.get(User, assignee)
    membership = select(ProjectMembership.id).where(
        ProjectMembership.project_id == project_id,
        ProjectMembership.user_id == assignee,
    )
    if not user or not user.is_active or (user.role != UserRole.ADMIN and db.scalar(membership) is None):
        raise HTTPException(422, "Assignee must have project access")


def require_defect(db, actor, defect_id, write=False):
    if actor.is_demo:
        raise HTTPException(404, "Defect not found")
    stmt = select(Defect).where(Defect.id == defect_id)
    row = db.scalar(stmt.with_for_update() if write else stmt)
    if not row:
        raise HTTPException(404, "Defect not found")
    ensure_project_access(db, actor, row.project_id, write=write)
    return row


@router.post("", status_code=201)
def create_defect(data: DefectCreate, db: Db, actor: Actor):
    ensure_project_access(db, actor, data.project_id, write=True)
    for model, key in ((TestCase, data.test_case_id), (ExecutionJob, data.execution_id)):
        if key:
            item = db.get(model, key)
            if not item or item.project_id != data.project_id:
                raise HTTPException(404, "Referenced record not found")
    check_assignee(db, data.project_id, data.assigned_user_id)
    fingerprint = hashlib.sha256(f"manual:{data.test_case_id}:{data.title.casefold()}".encode()).hexdigest()
    statement = insert(Defect).values(
        **data.model_dump(),
        status="OPEN",
        fingerprint=fingerprint,
        evidence_refs=[],
        occurrence_count=1,
    )
    defect_id = db.scalar(statement.on_conflict_do_nothing(constraint="uq_defect_fingerprint").returning(Defect.id))
    if not defect_id:
        raise HTTPException(409, "A matching defect already exists")
    db.add(
        DefectHistory(
            defect_id=defect_id,
            actor_id=actor.user_id,
            execution_id=data.execution_id,
            event="CREATED",
            changes={"status": "OPEN"},
        )
    )
    db.commit()
    return db.get(Defect, defect_id)


@router.get("")
def list_defects(
    db: Db,
    actor: Actor,
    project_id: uuid.UUID | None = None,
    status: DefectStatus | None = None,
    severity: Severity | None = None,
    priority: Severity | None = None,
    assigned_user_id: uuid.UUID | None = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    limit: Limit = 50,
    offset: Offset = 0,
):
    conditions = [project_scope(db, actor, Defect.project_id)]
    for column, value in (
        (Defect.project_id, project_id),
        (Defect.status, status),
        (Defect.severity, severity),
        (Defect.priority, priority),
        (Defect.assigned_user_id, assigned_user_id),
    ):
        if value is not None:
            conditions.append(column == value)
    if search:
        conditions.append(Defect.title.icontains(search, autoescape=True))
    return {
        "items": list(
            db.scalars(
                select(Defect)
                .where(*conditions)
                .order_by(Defect.created_at.desc(), Defect.id)
                .offset(offset)
                .limit(limit)
            )
        ),
        "total": db.scalar(select(func.count()).select_from(Defect).where(*conditions)),
    }


@router.get("/summary")
def defect_summary(db: Db, actor: Actor, project_id: uuid.UUID | None = None):
    statement = select(Defect.status, func.count()).where(project_scope(db, actor, Defect.project_id))
    if project_id:
        statement = statement.where(Defect.project_id == project_id)
    counts = dict(db.execute(statement.group_by(Defect.status)).all())
    return {status.value: counts.get(status.value, 0) for status in DefectStatus}


@router.get("/{defect_id}")
def read_defect(defect_id: uuid.UUID, db: Db, actor: Actor):
    return require_defect(db, actor, defect_id)


@router.patch("/{defect_id}")
def update_defect(defect_id: uuid.UUID, data: DefectPatch, db: Db, actor: Actor):
    row = require_defect(db, actor, defect_id, write=True)
    fields = data.model_dump(exclude_unset=True)
    if any(value is None and key != "assigned_user_id" for key, value in fields.items()):
        raise HTTPException(422, "Only assignment can be cleared")
    if data.status and data.status != row.status and data.status not in TRANSITIONS[row.status]:
        raise HTTPException(409, "Invalid defect status transition")
    check_assignee(db, row.project_id, data.assigned_user_id)
    changes = {}
    for key, value in fields.items():
        previous = getattr(row, key)
        if previous != value:
            changes[key] = {
                "from": str(previous) if previous is not None else None,
                "to": str(value) if value is not None else None,
            }
            setattr(row, key, value)
    if changes:
        db.add(DefectHistory(defect_id=row.id, actor_id=actor.user_id, event="UPDATED", changes=changes))
        db.commit()
    return row


@router.get("/{defect_id}/history")
def defect_history(defect_id: uuid.UUID, db: Db, actor: Actor, limit: Limit = 50, offset: Offset = 0):
    require_defect(db, actor, defect_id)
    return {
        "items": list(
            db.scalars(
                select(DefectHistory)
                .where(DefectHistory.defect_id == defect_id)
                .order_by(DefectHistory.created_at, DefectHistory.id)
                .offset(offset)
                .limit(limit)
            )
        )
    }

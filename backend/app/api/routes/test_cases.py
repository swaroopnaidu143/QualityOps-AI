"""Project-scoped test case CRUD; all specification data is inert."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.test_case import (
    TestCase,
    TestCaseStatus,
    TestCaseVersion,
    TestCategory,
    TestPriority,
)
from backend.app.schemas.test_case import TestCaseCreate, TestCasePage, TestCaseRead, TestCaseUpdate
from backend.app.security.audit import record_audit
from backend.app.security.dependencies import (
    allowed_project_ids,
    ensure_project_access,
    get_current_principal,
)
from backend.app.security.principal import Principal

router = APIRouter(prefix="/test-cases", tags=["test cases"])


@router.post("", response_model=TestCaseRead, status_code=201)
def create(
    payload: TestCaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    ensure_project_access(db, principal, payload.project_id, write=True)
    values = payload.model_dump(mode="json")
    values["steps"] = [step.model_dump() for step in payload.steps]
    row = TestCase(**values, created_by=principal.user_id)
    db.add(row)
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_case.create",
        resource_type="test_case",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(row)
    return row


@router.get("", response_model=TestCasePage)
def list_cases(
    project_id: uuid.UUID | None = None,
    priority: TestPriority | None = None,
    status_filter: TestCaseStatus | None = Query(None, alias="status"),
    test_type: TestCategory | None = None,
    search: str | None = Query(None, max_length=200),
    sort: str = Query("created_at", pattern="^(created_at|updated_at|title|priority)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    allowed = allowed_project_ids(db, principal)
    q, count = select(TestCase), select(func.count()).select_from(TestCase)
    filters = []
    if allowed is not None:
        filters.append(TestCase.project_id.in_(allowed))
    if project_id:
        filters.append(TestCase.project_id == project_id)
    if priority:
        filters.append(TestCase.priority == priority)
    if status_filter:
        filters.append(TestCase.status == status_filter)
    if test_type:
        filters.append(TestCase.test_type == test_type)
    if search:
        term = f"%{search.strip()}%"
        filters.append(TestCase.title.ilike(term) | TestCase.description.ilike(term))
    for condition in filters:
        q, count = q.where(condition), count.where(condition)
    rows = list(db.scalars(q.order_by(getattr(TestCase, sort)).limit(limit).offset(offset)))
    return {"items": rows, "total": db.scalar(count) or 0, "limit": limit, "offset": offset}


@router.get("/{case_id}", response_model=TestCaseRead)
def get_case(
    case_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestCase, case_id)
    if row is None:
        raise HTTPException(404, "Test case not found")
    ensure_project_access(db, principal, row.project_id)
    return row


@router.patch("/{case_id}", response_model=TestCaseRead)
def update(
    case_id: uuid.UUID,
    payload: TestCaseUpdate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestCase, case_id)
    if row is None:
        raise HTTPException(404, "Test case not found")
    ensure_project_access(db, principal, row.project_id, write=True)
    snap_keys = (
        "title",
        "description",
        "preconditions",
        "steps",
        "expected_result",
        "priority",
        "test_type",
        "categories",
        "automation_type",
        "status",
        "requirement_reference",
        "version",
    )
    snapshot = {key: getattr(row, key) for key in snap_keys}
    snapshot = {key: (value.value if hasattr(value, "value") else value) for key, value in snapshot.items()}
    db.add(
        TestCaseVersion(
            test_case_id=row.id,
            version=row.version,
            snapshot=snapshot,
            changed_by=principal.user_id,
        )
    )
    for key, value in payload.model_dump(exclude_unset=True, mode="json").items():
        setattr(row, key, value)
    row.updated_by = principal.user_id
    row.version += 1
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_case.update",
        resource_type="test_case",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
        metadata={"changed_fields": list(payload.model_fields_set)},
    )
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{case_id}", status_code=204)
def archive(
    case_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestCase, case_id)
    if row is None:
        raise HTTPException(404, "Test case not found")
    ensure_project_access(db, principal, row.project_id, write=True)
    snapshot_keys = (
        "title",
        "description",
        "preconditions",
        "steps",
        "expected_result",
        "priority",
        "test_type",
        "categories",
        "automation_type",
        "status",
        "requirement_reference",
        "version",
    )
    snapshot = {key: getattr(row, key) for key in snapshot_keys}
    snapshot = {key: value.value if hasattr(value, "value") else value for key, value in snapshot.items()}
    db.add(TestCaseVersion(test_case_id=row.id, version=row.version, snapshot=snapshot, changed_by=principal.user_id))
    row.status = TestCaseStatus.ARCHIVED
    row.updated_by = principal.user_id
    row.version += 1
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_case.archive",
        resource_type="test_case",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()


@router.get("/{case_id}/versions")
def list_versions(
    case_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    row = get_case(case_id, db, principal)
    scope = TestCaseVersion.test_case_id == row.id
    rows = db.scalars(
        select(TestCaseVersion).where(scope).order_by(TestCaseVersion.version.desc()).offset(offset).limit(limit)
    )
    return {
        "items": [
            {"version": version.version, "snapshot": version.snapshot, "recorded_at": version.created_at}
            for version in rows
        ],
        "total": db.scalar(select(func.count()).select_from(TestCaseVersion).where(scope)),
    }

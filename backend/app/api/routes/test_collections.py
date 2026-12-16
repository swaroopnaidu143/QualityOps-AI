"""Test suite and plan management with database-enforced project boundaries."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.models.test_case import TestCase
from backend.app.models.test_plan import PlanStatus, TestPlan, TestPlanSuite
from backend.app.models.test_suite import SuiteStatus, TestSuite, TestSuiteCase
from backend.app.schemas.test_plan import (
    AddSuiteToPlan,
    TestPlanCreate,
    TestPlanPage,
    TestPlanRead,
    TestPlanUpdate,
)
from backend.app.schemas.test_suite import (
    AddCaseToSuite,
    SuiteCaseOrderUpdate,
    TestSuiteCreate,
    TestSuitePage,
    TestSuiteRead,
    TestSuiteUpdate,
)
from backend.app.security.audit import record_audit
from backend.app.security.dependencies import (
    allowed_project_ids,
    ensure_project_access,
    get_current_principal,
)
from backend.app.security.principal import Principal

router = APIRouter(tags=["test suites and plans"])


def page_query(model, project_id, search, state, limit, offset, db, principal):
    allowed = allowed_project_ids(db, principal)
    q, count = select(model), select(func.count()).select_from(model)
    filters = []
    if allowed is not None:
        filters.append(model.project_id.in_(allowed))
    if project_id:
        filters.append(model.project_id == project_id)
    if search:
        filters.append(model.name.ilike(f"%{search.strip()}%"))
    if state is not None:
        filters.append(model.status == state)
    for f in filters:
        q, count = q.where(f), count.where(f)
    rows = list(db.scalars(q.order_by(model.created_at.desc()).limit(limit).offset(offset)))
    return {"items": rows, "total": db.scalar(count) or 0, "limit": limit, "offset": offset}


@router.post("/test-suites", response_model=TestSuiteRead, status_code=201)
def create_suite(
    payload: TestSuiteCreate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    ensure_project_access(db, principal, payload.project_id, write=True)
    row = TestSuite(**payload.model_dump(), created_by=principal.user_id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Suite name already exists in this project") from None
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_suite.create",
        resource_type="test_suite",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(row)
    return row


@router.get("/test-suites", response_model=TestSuitePage)
def list_suites(
    project_id: uuid.UUID | None = None,
    search: str | None = Query(None, max_length=200),
    state: SuiteStatus | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    return page_query(TestSuite, project_id, search, state, limit, offset, db, principal)


@router.get("/test-suites/{suite_id}", response_model=TestSuiteRead)
def get_suite(
    suite_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestSuite, suite_id)
    if row is None:
        raise HTTPException(404, "Suite not found")
    ensure_project_access(db, principal, row.project_id)
    return row


@router.patch("/test-suites/{suite_id}", response_model=TestSuiteRead)
def update_suite(
    suite_id: uuid.UUID,
    payload: TestSuiteUpdate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestSuite, suite_id)
    if row is None:
        raise HTTPException(404, "Suite not found")
    ensure_project_access(db, principal, row.project_id, write=True)
    for key, val in payload.model_dump(exclude_unset=True).items():
        setattr(row, key, val)
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_suite.update",
        resource_type="test_suite",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Suite update conflicts with existing data") from None
    db.refresh(row)
    return row


@router.delete("/test-suites/{suite_id}", status_code=204)
def archive_suite(
    suite_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestSuite, suite_id)
    if row is None:
        raise HTTPException(404, "Suite not found")
    ensure_project_access(db, principal, row.project_id, write=True)
    row.status = SuiteStatus.ARCHIVED
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_suite.archive",
        resource_type="test_suite",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()


@router.post("/test-suites/{suite_id}/cases", status_code=201)
def add_case(
    suite_id: uuid.UUID,
    payload: AddCaseToSuite,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    suite, case = db.get(TestSuite, suite_id), db.get(TestCase, payload.test_case_id)
    if suite is None or case is None or suite.project_id != case.project_id:
        raise HTTPException(404, "Suite or test case not found")
    ensure_project_access(db, principal, suite.project_id, write=True)
    link = TestSuiteCase(
        project_id=suite.project_id,
        suite_id=suite.id,
        test_case_id=case.id,
        execution_order=payload.execution_order,
    )
    db.add(link)
    try:
        db.flush()
        record_audit(
            db,
            actor_user_id=principal.user_id,
            action="test_suite.case_add",
            resource_type="test_suite",
            resource_id=suite.id,
            outcome="success",
            request_id=getattr(request.state, "request_id", None),
            metadata={"project_id": str(suite.project_id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate case or execution order") from None
    return {"id": link.id, "execution_order": link.execution_order}


@router.get("/test-suites/{suite_id}/cases")
def list_suite_cases(
    suite_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    suite = db.get(TestSuite, suite_id)
    if suite is None:
        raise HTTPException(404, "Suite not found")
    ensure_project_access(db, principal, suite.project_id)
    rows = db.execute(
        select(TestCase, TestSuiteCase.execution_order)
        .join(TestSuiteCase, TestSuiteCase.test_case_id == TestCase.id)
        .where(TestSuiteCase.suite_id == suite.id)
        .order_by(TestSuiteCase.execution_order)
    ).all()
    return {
        "items": [
            {"id": case.id, "title": case.title, "status": case.status, "execution_order": order}
            for case, order in rows
        ],
        "total": len(rows),
    }


@router.delete("/test-suites/{suite_id}/cases/{case_id}", status_code=204)
def remove_case(
    suite_id: uuid.UUID,
    case_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    suite = db.get(TestSuite, suite_id)
    if suite is None:
        raise HTTPException(404, "Suite not found")
    ensure_project_access(db, principal, suite.project_id, write=True)
    link = db.scalar(
        select(TestSuiteCase).where(TestSuiteCase.suite_id == suite_id, TestSuiteCase.test_case_id == case_id)
    )
    if link is None:
        raise HTTPException(404, "Suite case link not found")
    db.delete(link)
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_suite.case_remove",
        resource_type="test_suite",
        resource_id=suite_id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
        metadata={"project_id": str(suite.project_id)},
    )
    db.commit()


@router.patch("/test-suites/{suite_id}/cases/{case_id}/order", status_code=204)
def reorder_case(
    suite_id: uuid.UUID,
    case_id: uuid.UUID,
    payload: SuiteCaseOrderUpdate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    suite = db.get(TestSuite, suite_id)
    if suite is None:
        raise HTTPException(404, "Suite not found")
    ensure_project_access(db, principal, suite.project_id, write=True)
    link = db.scalar(
        select(TestSuiteCase).where(TestSuiteCase.suite_id == suite_id, TestSuiteCase.test_case_id == case_id)
    )
    if link is None:
        raise HTTPException(404, "Suite case link not found")
    link.execution_order = payload.execution_order
    try:
        db.flush()
        record_audit(
            db,
            actor_user_id=principal.user_id,
            action="test_suite.case_reorder",
            resource_type="test_suite",
            resource_id=suite_id,
            outcome="success",
            request_id=getattr(request.state, "request_id", None),
            metadata={"project_id": str(suite.project_id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Execution order already used") from None


@router.post("/test-plans", response_model=TestPlanRead, status_code=201)
def create_plan(
    payload: TestPlanCreate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    ensure_project_access(db, principal, payload.project_id, write=True)
    row = TestPlan(**payload.model_dump(), created_by=principal.user_id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Plan name already exists in this project") from None
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_plan.create",
        resource_type="test_plan",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(row)
    return row


@router.get("/test-plans", response_model=TestPlanPage)
def list_plans(
    project_id: uuid.UUID | None = None,
    search: str | None = Query(None, max_length=200),
    state: PlanStatus | None = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    return page_query(TestPlan, project_id, search, state, limit, offset, db, principal)


@router.get("/test-plans/{plan_id}", response_model=TestPlanRead)
def get_plan(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestPlan, plan_id)
    if row is None:
        raise HTTPException(404, "Plan not found")
    ensure_project_access(db, principal, row.project_id)
    return row


@router.patch("/test-plans/{plan_id}", response_model=TestPlanRead)
def update_plan(
    plan_id: uuid.UUID,
    payload: TestPlanUpdate,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestPlan, plan_id)
    if row is None:
        raise HTTPException(404, "Plan not found")
    ensure_project_access(db, principal, row.project_id, write=True)
    changes = payload.model_dump(exclude_unset=True)
    start, end = changes.get("start_date", row.start_date), changes.get("end_date", row.end_date)
    if start and end and end < start:
        raise HTTPException(422, "end_date must be on or after start_date")
    for key, val in changes.items():
        setattr(row, key, val)
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_plan.update",
        resource_type="test_plan",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(row)
    return row


@router.delete("/test-plans/{plan_id}", status_code=204)
def archive_plan(
    plan_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    row = db.get(TestPlan, plan_id)
    if row is None:
        raise HTTPException(404, "Plan not found")
    ensure_project_access(db, principal, row.project_id, write=True)
    row.status = PlanStatus.ARCHIVED
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_plan.archive",
        resource_type="test_plan",
        resource_id=row.id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()


@router.post("/test-plans/{plan_id}/suites", status_code=201)
def attach_suite(
    plan_id: uuid.UUID,
    payload: AddSuiteToPlan,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    plan, suite = db.get(TestPlan, plan_id), db.get(TestSuite, payload.suite_id)
    if plan is None or suite is None or plan.project_id != suite.project_id:
        raise HTTPException(404, "Plan or suite not found")
    ensure_project_access(db, principal, plan.project_id, write=True)
    link = TestPlanSuite(
        project_id=plan.project_id,
        plan_id=plan.id,
        suite_id=suite.id,
        suite_order=payload.suite_order,
    )
    db.add(link)
    try:
        db.flush()
        record_audit(
            db,
            actor_user_id=principal.user_id,
            action="test_plan.suite_attach",
            resource_type="test_plan",
            resource_id=plan.id,
            outcome="success",
            request_id=getattr(request.state, "request_id", None),
            metadata={"project_id": str(plan.project_id)},
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Duplicate suite or order") from None
    return {"id": link.id, "suite_order": link.suite_order}


@router.get("/test-plans/{plan_id}/suites")
def list_plan_suites(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    plan = db.get(TestPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "Plan not found")
    ensure_project_access(db, principal, plan.project_id)
    rows = db.execute(
        select(TestSuite, TestPlanSuite.suite_order)
        .join(TestPlanSuite, TestPlanSuite.suite_id == TestSuite.id)
        .where(TestPlanSuite.plan_id == plan.id)
        .order_by(TestPlanSuite.suite_order)
    ).all()
    return {
        "items": [
            {"id": suite.id, "name": suite.name, "status": suite.status, "suite_order": order} for suite, order in rows
        ],
        "total": len(rows),
    }


@router.delete("/test-plans/{plan_id}/suites/{suite_id}", status_code=204)
def detach_suite(
    plan_id: uuid.UUID,
    suite_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_current_principal),
):
    plan = db.get(TestPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "Plan not found")
    ensure_project_access(db, principal, plan.project_id, write=True)
    link = db.scalar(select(TestPlanSuite).where(TestPlanSuite.plan_id == plan_id, TestPlanSuite.suite_id == suite_id))
    if link is None:
        raise HTTPException(404, "Plan suite link not found")
    db.delete(link)
    record_audit(
        db,
        actor_user_id=principal.user_id,
        action="test_plan.suite_detach",
        resource_type="test_plan",
        resource_id=plan_id,
        outcome="success",
        request_id=getattr(request.state, "request_id", None),
        metadata={"project_id": str(plan.project_id)},
    )
    db.commit()

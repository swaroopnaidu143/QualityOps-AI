"""Administrator-only user and membership operations."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth.passwords import hash_password
from backend.app.models.auth_session import AuthSession
from backend.app.models.project import Project
from backend.app.models.project_membership import ProjectMembership
from backend.app.models.user import User, UserRole
from backend.app.schemas.user import UserCreate, UserUpdate
from backend.app.security.audit import record_audit


class UserService:
    def __init__(self, db: Session):
        self.db = db

    def list_users(
        self,
        *,
        limit: int,
        offset: int,
        search: str | None,
        role: UserRole | None,
        active: bool | None,
    ):
        query = select(User)
        count = select(func.count()).select_from(User)
        if search:
            pattern = f"%{search.strip()}%"
            condition = User.email.ilike(pattern) | User.full_name.ilike(pattern)
            query, count = query.where(condition), count.where(condition)
        if role is not None:
            query, count = query.where(User.role == role), count.where(User.role == role)
        if active is not None:
            query, count = (
                query.where(User.is_active.is_(active)),
                count.where(User.is_active.is_(active)),
            )
        rows = list(self.db.scalars(query.order_by(User.created_at.desc()).limit(limit).offset(offset)))
        return rows, self.db.scalar(count) or 0

    def get_user(self, user_id: uuid.UUID) -> User:
        user = self.db.get(User, user_id)
        if user is None:
            raise HTTPException(status_code=404, detail="User not found")
        return user

    def create_user(self, payload: UserCreate, *, actor_id: uuid.UUID, request_id: str | None) -> User:
        user = User(
            full_name=payload.full_name,
            email=str(payload.email).casefold(),
            password_hash=hash_password(payload.password),
            role=payload.role,
        )
        self.db.add(user)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=409, detail="A user with this email already exists") from exc
        record_audit(
            self.db,
            actor_user_id=actor_id,
            action="user.create",
            resource_type="user",
            resource_id=user.id,
            outcome="success",
            request_id=request_id,
            metadata={"role": user.role.value},
        )
        self.db.commit()
        self.db.refresh(user)
        return user

    def update_user(
        self,
        user_id: uuid.UUID,
        payload: UserUpdate,
        *,
        actor_id: uuid.UUID,
        request_id: str | None,
    ) -> User:
        self.db.execute(text("SELECT pg_advisory_xact_lock(814728310)"))
        user = self.db.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is None:
            self.db.rollback()
            raise HTTPException(status_code=404, detail="User not found")
        changes = payload.model_dump(exclude_unset=True)
        next_role = changes.get("role", user.role)
        next_active = changes.get("is_active", user.is_active)
        demoting_active_admin = (
            user.role == UserRole.ADMIN and user.is_active and (next_role != UserRole.ADMIN or not next_active)
        )
        if demoting_active_admin:
            admin_count = (
                self.db.scalar(
                    select(func.count()).select_from(User).where(User.role == UserRole.ADMIN, User.is_active.is_(True))
                )
                or 0
            )
            if admin_count <= 1:
                self.db.rollback()
                raise HTTPException(status_code=409, detail="The last active administrator cannot be removed")
        for key, value in changes.items():
            setattr(user, key, str(value).casefold() if key == "email" and value is not None else value)
        permission_changed = "role" in changes or changes.get("is_active") is False
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=409, detail="User update conflicts with existing data") from exc
        if permission_changed:
            self.db.execute(
                update(AuthSession)
                .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC))
            )
        record_audit(
            self.db,
            actor_user_id=actor_id,
            action="user.update",
            resource_type="user",
            resource_id=user.id,
            outcome="success",
            request_id=request_id,
            metadata={
                "changed_fields": list(changes),
                "role": user.role.value,
                "is_active": user.is_active,
            },
        )
        self.db.commit()
        self.db.refresh(user)
        return user

    def assign_project(
        self,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        request_id: str | None,
    ) -> ProjectMembership:
        user, project = self.get_user(user_id), self.db.get(Project, project_id)
        if project is None or project.status.value != "active":
            raise HTTPException(status_code=404, detail="Project not found")
        if user.role == UserRole.ADMIN:
            raise HTTPException(status_code=409, detail="Administrators already have global project access")
        existing = self.db.scalar(
            select(ProjectMembership).where(
                ProjectMembership.user_id == user_id, ProjectMembership.project_id == project_id
            )
        )
        if existing:
            raise HTTPException(status_code=409, detail="Project membership already exists")
        membership = ProjectMembership(user_id=user_id, project_id=project_id)
        self.db.add(membership)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=409, detail="Project membership already exists") from exc
        self._invalidate_user_sessions(user_id)
        record_audit(
            self.db,
            actor_user_id=actor_id,
            action="membership.assign",
            resource_type="project_membership",
            resource_id=membership.id,
            outcome="success",
            request_id=request_id,
            metadata={"target_user_id": str(user_id), "target_project_id": str(project_id)},
        )
        self.db.commit()
        self.db.refresh(membership)
        return membership

    def remove_project(
        self,
        user_id: uuid.UUID,
        project_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        request_id: str | None,
    ) -> None:
        self.get_user(user_id)
        membership = self.db.scalar(
            select(ProjectMembership).where(
                ProjectMembership.user_id == user_id, ProjectMembership.project_id == project_id
            )
        )
        if membership is None:
            raise HTTPException(status_code=404, detail="Project membership not found")
        self.db.delete(membership)
        self._invalidate_user_sessions(user_id)
        record_audit(
            self.db,
            actor_user_id=actor_id,
            action="membership.remove",
            resource_type="project_membership",
            resource_id=membership.id,
            outcome="success",
            request_id=request_id,
            metadata={"target_user_id": str(user_id), "target_project_id": str(project_id)},
        )
        self.db.commit()

    def _invalidate_user_sessions(self, user_id: uuid.UUID) -> None:
        self.db.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )

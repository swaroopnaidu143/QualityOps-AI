"""Password authentication, refresh rotation, reuse detection and logout."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.app.auth.passwords import hash_password, password_needs_rehash, verify_password
from backend.app.auth.tokens import hash_refresh_token, issue_access_token, new_refresh_token
from backend.app.core.config import Settings
from backend.app.models.auth_session import AuthRefreshTokenHistory, AuthSession, SessionType
from backend.app.models.project import Project
from backend.app.models.user import User
from backend.app.security.audit import record_audit

_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def _identifier_hash(email: str) -> str:
    return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()


def _user_response(user: User) -> dict:
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role.value,
        "is_demo": False,
    }


def authenticate(db: Session, *, email: str, password: str, settings: Settings, request_id: str | None) -> dict | None:
    normalized = email.strip().casefold()
    user = db.scalar(select(User).where(User.email == normalized))
    matched = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not matched or not user.is_active:
        record_audit(
            db,
            actor_user_id=None,
            action="auth.login",
            resource_type="user",
            resource_id=user.id if user else None,
            outcome="denied",
            request_id=request_id,
            metadata={
                "identifier_hash": _identifier_hash(normalized),
                "reason": "invalid_credentials",
            },
        )
        db.commit()
        return None
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    now = datetime.now(UTC)
    refresh = new_refresh_token()
    session_id = uuid.uuid4()
    auth_session = AuthSession(
        id=session_id,
        user_id=user.id,
        refresh_token_hash=hash_refresh_token(refresh),
        token_family_id=uuid.uuid4(),
        session_type=SessionType.USER,
        expires_at=now + timedelta(days=settings.refresh_session_days),
        last_used_at=now,
    )
    user.last_login_at = now
    db.add(auth_session)
    record_audit(
        db,
        actor_user_id=user.id,
        action="auth.login",
        resource_type="auth_session",
        resource_id=session_id,
        outcome="success",
        request_id=request_id,
        metadata={"role": user.role.value},
    )
    access = issue_access_token(str(user.id), session_id, settings, now=now)
    db.commit()
    return {
        "access_token": access,
        "refresh_token": refresh,
        "expires_in": settings.access_token_minutes * 60,
        "user": _user_response(user),
    }


def create_demo_session(db: Session, *, project: Project, settings: Settings, request_id: str | None) -> dict:
    now = datetime.now(UTC)
    session_id = uuid.uuid4()
    auth_session = AuthSession(
        id=session_id,
        session_type=SessionType.DEMO,
        demo_project_id=project.id,
        expires_at=now + timedelta(minutes=settings.demo_session_minutes),
    )
    db.add(auth_session)
    record_audit(
        db,
        actor_user_id=None,
        action="auth.demo_session",
        resource_type="auth_session",
        resource_id=session_id,
        outcome="success",
        request_id=request_id,
        metadata={"project_id": str(project.id)},
    )
    access = issue_access_token("demo", session_id, settings, is_demo=True, now=now)
    db.commit()
    return {
        "access_token": access,
        "expires_in": settings.demo_session_minutes * 60,
        "user": {
            "id": None,
            "full_name": "Demo Guest",
            "email": None,
            "role": "VIEWER",
            "is_demo": True,
        },
    }


def rotate_refresh_token(
    db: Session, *, raw_token: str | None, settings: Settings, request_id: str | None
) -> dict | None:
    if not raw_token or len(raw_token) > 512:
        return None
    digest = hash_refresh_token(raw_token)
    now = datetime.now(UTC)
    auth_session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == digest).with_for_update())
    if auth_session is None:
        previous = db.scalar(
            select(AuthRefreshTokenHistory).where(AuthRefreshTokenHistory.token_hash == digest).with_for_update()
        )
        if previous is not None:
            reused_session = db.scalar(
                select(AuthSession).where(AuthSession.id == previous.session_id).with_for_update()
            )
            if reused_session is not None and reused_session.token_family_id is not None:
                db.execute(
                    update(AuthSession)
                    .where(
                        AuthSession.token_family_id == reused_session.token_family_id,
                        AuthSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=now)
                )
                record_audit(
                    db,
                    actor_user_id=reused_session.user_id,
                    action="auth.refresh_reuse",
                    resource_type="auth_session",
                    resource_id=reused_session.id,
                    outcome="revoked",
                    request_id=request_id,
                    metadata={"reason": "refresh_token_reuse"},
                )
                db.commit()
                return None
        record_audit(
            db,
            actor_user_id=None,
            action="auth.refresh",
            resource_type="auth_session",
            resource_id=None,
            outcome="denied",
            request_id=request_id,
            metadata={"reason": "invalid_refresh_token"},
        )
        db.commit()
        return None
    if (
        auth_session.session_type != SessionType.USER
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
        or auth_session.user_id is None
    ):
        db.rollback()
        return None
    user = db.get(User, auth_session.user_id)
    if user is None or not user.is_active:
        auth_session.revoked_at = now
        record_audit(
            db,
            actor_user_id=auth_session.user_id,
            action="auth.refresh",
            resource_type="auth_session",
            resource_id=auth_session.id,
            outcome="denied",
            request_id=request_id,
            metadata={"reason": "inactive_account"},
        )
        db.commit()
        return None
    next_refresh = new_refresh_token()
    db.add(AuthRefreshTokenHistory(session_id=auth_session.id, token_hash=digest, used_at=now))
    auth_session.refresh_token_hash = hash_refresh_token(next_refresh)
    auth_session.last_used_at = now
    access = issue_access_token(str(user.id), auth_session.id, settings, now=now)
    record_audit(
        db,
        actor_user_id=user.id,
        action="auth.refresh",
        resource_type="auth_session",
        resource_id=auth_session.id,
        outcome="success",
        request_id=request_id,
    )
    db.commit()
    return {
        "access_token": access,
        "refresh_token": next_refresh,
        "expires_in": settings.access_token_minutes * 60,
        "user": _user_response(user),
    }


def revoke_session(db: Session, *, session_id: uuid.UUID, user_id: uuid.UUID, request_id: str | None) -> None:
    session = db.get(AuthSession, session_id)
    if session and session.user_id == user_id and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        record_audit(
            db,
            actor_user_id=user_id,
            action="auth.logout",
            resource_type="auth_session",
            resource_id=session_id,
            outcome="success",
            request_id=request_id,
        )
        db.commit()


def revoke_all_sessions(db: Session, *, user_id: uuid.UUID, request_id: str | None) -> int:
    now = datetime.now(UTC)
    sessions = list(
        db.scalars(
            select(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .with_for_update()
        )
    )
    for session in sessions:
        session.revoked_at = now
    record_audit(
        db,
        actor_user_id=user_id,
        action="auth.logout_all",
        resource_type="auth_session",
        resource_id=None,
        outcome="success",
        request_id=request_id,
        metadata={"count": len(sessions)},
    )
    db.commit()
    return len(sessions)

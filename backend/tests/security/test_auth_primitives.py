"""Security primitive tests without bypassing the token/password implementations."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from backend.app.auth.passwords import hash_password, password_needs_rehash, verify_password
from backend.app.auth.tokens import (
    TokenValidationError,
    decode_access_token,
    hash_refresh_token,
    issue_access_token,
    new_refresh_token,
)
from backend.app.core.config import Settings
from backend.app.models.user import UserRole
from backend.app.security.audit import sanitize_metadata
from backend.app.security.principal import Principal


def settings():
    return Settings(_env_file=None, JWT_SECRET_KEY=SecretStr("a" * 64))


def test_password_hash_is_not_plaintext():
    hashed = hash_password("Correct-horse-battery-19!")
    assert hashed != "Correct-horse-battery-19!"
    assert hashed.startswith("$argon2")


def test_password_hash_verifies_valid_value():
    hashed = hash_password("Correct-horse-battery-19!")
    assert verify_password("Correct-horse-battery-19!", hashed)


def test_password_hash_rejects_invalid_value():
    hashed = hash_password("Correct-horse-battery-19!")
    assert not verify_password("wrong", hashed)


def test_password_rehash_policy_accepts_current_hash():
    assert not password_needs_rehash(hash_password("Correct-horse-battery-19!"))


def test_access_token_has_valid_claims():
    cfg, sid, uid = settings(), uuid.uuid4(), uuid.uuid4()
    token = issue_access_token(str(uid), sid, cfg)
    claims = decode_access_token(token, cfg)
    assert claims["sid"] == str(sid) and claims["sub"] == str(uid) and claims["typ"] == "access"


def test_access_token_is_bound_to_issuer():
    token = issue_access_token("user", uuid.uuid4(), settings())
    with pytest.raises(TokenValidationError):
        decode_access_token(token, Settings(_env_file=None, JWT_SECRET_KEY=SecretStr("a" * 64), JWT_ISSUER="other"))


def test_access_token_is_bound_to_audience():
    token = issue_access_token("user", uuid.uuid4(), settings())
    with pytest.raises(TokenValidationError):
        decode_access_token(token, Settings(_env_file=None, JWT_SECRET_KEY=SecretStr("a" * 64), JWT_AUDIENCE="other"))


def test_access_token_expiry_is_enforced():
    cfg = settings()
    token = issue_access_token("user", uuid.uuid4(), cfg, now=datetime.now(UTC) - timedelta(minutes=30))
    with pytest.raises(TokenValidationError):
        decode_access_token(token, cfg)


def test_demo_token_has_explicit_claim():
    cfg = settings()
    sid = uuid.uuid4()
    claims = decode_access_token(issue_access_token("demo", sid, cfg, is_demo=True), cfg)
    assert claims["demo"] is True


def test_refresh_tokens_are_cryptographically_random():
    first, second = new_refresh_token(), new_refresh_token()
    assert first != second and len(first) >= 60


def test_refresh_token_hash_is_one_way_digest():
    token = new_refresh_token()
    assert hash_refresh_token(token) != token
    assert len(hash_refresh_token(token)) == 64


def test_audit_sanitizer_removes_sensitive_metadata():
    clean = sanitize_metadata({"role": "VIEWER", "password": "secret", "access_token": "raw", "token": "raw"})
    assert clean == {"role": "VIEWER"}


def test_audit_sanitizer_drops_unknown_fields():
    assert sanitize_metadata({"private_url": "http://internal", "role": "ADMIN"}) == {"role": "ADMIN"}


def test_principal_role_uses_enum_values():
    principal = Principal(uuid.uuid4(), uuid.uuid4(), UserRole.VIEWER)
    assert principal.role == UserRole.VIEWER and not principal.is_demo


def test_jwt_key_minimum_length_is_enforced():
    cfg = Settings(_env_file=None, JWT_SECRET_KEY=SecretStr("short"))
    with pytest.raises(TokenValidationError):
        decode_access_token("invalid", cfg)

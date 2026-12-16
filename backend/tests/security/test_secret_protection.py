"""Configuration, logging, and repository secret-protection checks."""

import logging
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.core.logging import JsonFormatter

ROOT = Path(__file__).resolve().parents[3]


def test_settings_repr_does_not_expose_secret():
    marker = "sensitive-marker-value"
    settings = Settings(_env_file=None, POSTGRES_PASSWORD=marker, REDIS_PASSWORD=marker)
    assert marker not in repr(settings)


def test_json_log_formatter_omits_unapproved_secret_fields():
    marker = "sensitive-marker-value"
    record = logging.LogRecord("test", logging.INFO, "", 1, "safe message", (), None)
    record.redis_password = marker
    formatted = JsonFormatter().format(record)
    assert marker not in formatted
    assert "safe message" in formatted


def test_env_is_git_ignored():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8-sig")
    assert ".env" in text.splitlines()
    assert "!.env.example" in text.splitlines()


def test_env_is_excluded_from_docker_build_context():
    text = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig")
    assert ".env" in text.splitlines()
    assert ".env.*" in text.splitlines()


def test_local_env_secrets_are_nonempty_unique_and_not_sample_values():
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value
    secrets = [values[key] for key in ("POSTGRES_PASSWORD", "REDIS_PASSWORD", "JWT_SECRET_KEY")]
    assert all(len(value) >= 32 for value in secrets)
    assert len(set(secrets)) == 3
    assert all(not value.startswith("replace-with-") for value in secrets)

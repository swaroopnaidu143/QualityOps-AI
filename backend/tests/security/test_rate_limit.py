"""Rate limiting is atomic and fails closed when Redis is unreachable."""

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.app.core.config import Settings
from backend.app.security import rate_limit


class RedisCounter:
    count = 0
    fail = False
    closed = False

    def eval(self, script, keys, key, ttl):
        if self.fail:
            raise ConnectionError("offline")
        self.count += 1
        return [self.count, 2000]

    def close(self):
        self.closed = True


def request():
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/login",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "server": ("localhost", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def test_rate_limit_increments_atomic_redis_counter(monkeypatch):
    fake = RedisCounter()
    monkeypatch.setattr(rate_limit.redis.Redis, "from_url", lambda *a, **kw: fake)
    rate_limit.enforce_rate_limit(request(), Settings(_env_file=None), operation="login", identity="acct", limit=2)
    assert fake.count == 1 and fake.closed


def test_rate_limit_returns_429_and_retry_after(monkeypatch):
    fake = RedisCounter()
    fake.count = 2
    monkeypatch.setattr(rate_limit.redis.Redis, "from_url", lambda *a, **kw: fake)
    with pytest.raises(HTTPException) as err:
        rate_limit.enforce_rate_limit(request(), Settings(_env_file=None), operation="login", identity="acct", limit=2)
    assert err.value.status_code == 429 and err.value.headers["Retry-After"] == "2"


def test_rate_limit_fails_closed_on_redis_error(monkeypatch):
    fake = RedisCounter()
    fake.fail = True
    monkeypatch.setattr(rate_limit.redis.Redis, "from_url", lambda *a, **kw: fake)
    with pytest.raises(HTTPException) as err:
        rate_limit.enforce_rate_limit(
            request(), Settings(_env_file=None), operation="refresh", identity="browser", limit=5
        )
    assert err.value.status_code == 503 and fake.closed


def test_rate_limit_uses_socket_source_not_forwarded_headers(monkeypatch):
    fake = RedisCounter()
    observed = []

    def evaluate(script, keys, key, ttl):
        observed.append(key)
        return [1, 2000]

    fake.eval = evaluate
    monkeypatch.setattr(rate_limit.redis.Redis, "from_url", lambda *a, **kw: fake)
    req = request()
    req.scope["headers"] = [(b"x-forwarded-for", b"192.0.2.3")]
    rate_limit.enforce_rate_limit(req, Settings(_env_file=None), operation="login", identity="acct", limit=5)
    assert "192.0.2.3" not in observed[0]

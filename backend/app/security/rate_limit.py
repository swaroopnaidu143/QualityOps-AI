"""Atomic Redis fixed-window rate limits; sensitive endpoints fail closed."""

import hashlib
import math

import redis
from fastapi import HTTPException, Request, status

from backend.app.core.config import Settings

_INCREMENT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('PTTL', KEYS[1])}
"""


def enforce_rate_limit(
    request: Request,
    settings: Settings,
    *,
    operation: str,
    identity: str,
    limit: int,
    window_seconds: int | None = None,
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    identity_hash = hashlib.sha256(f"{client_ip}:{identity}".encode()).hexdigest()
    key = f"qualityops:rate:{operation}:{identity_hash}"
    window = window_seconds or settings.rate_limit_window_seconds
    client = redis.Redis.from_url(
        settings.redis_url, socket_connect_timeout=1, socket_timeout=1, decode_responses=False
    )
    try:
        count, ttl_ms = client.eval(_INCREMENT, 1, key, window * 1000)
    except (redis.RedisError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication protection is temporarily unavailable",
        ) from exc
    finally:
        client.close()
    if int(count) > limit:
        retry_after = max(1, math.ceil(max(int(ttl_ms), 0) / 1000))
        raise HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(retry_after)})

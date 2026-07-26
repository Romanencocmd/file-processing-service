import hashlib

from redis import Redis
from redis.exceptions import RedisError

from .config import settings

RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {count, ttl}
"""

client = Redis.from_url(
    settings.redis_url,
    socket_connect_timeout=2,
    socket_timeout=2,
    health_check_interval=30,
)


class RateLimitUnavailable(RuntimeError):
    pass


def enforce_rate_limit(
    scope: str,
    identity: str,
    limit: int,
    window_seconds: int,
) -> int | None:
    """Return retry seconds when blocked, otherwise None."""
    fingerprint = hashlib.sha256(identity.casefold().encode("utf-8")).hexdigest()
    key = f"fileflow:rate:{scope}:{fingerprint}"
    try:
        count, ttl = client.eval(
            RATE_LIMIT_SCRIPT,
            1,
            key,
            window_seconds,
        )
    except RedisError as exc:
        raise RateLimitUnavailable("Rate-limit storage is unavailable") from exc
    if int(count) > limit:
        return max(int(ttl), 1)
    return None

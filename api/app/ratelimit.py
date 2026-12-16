"""Simple fixed-window counters in Redis for brute-force protection."""

from app.sessions import get_redis


def hit(key: str, limit: int, window_seconds: int) -> bool:
    """Record one attempt. Return True if the caller is now over the limit."""
    r = get_redis()
    full = f"rl:{key}"
    count = r.incr(full)
    if count == 1:
        r.expire(full, window_seconds)
    return count > limit


def is_limited(key: str, limit: int) -> bool:
    value = get_redis().get(f"rl:{key}")
    return value is not None and int(value) >= limit


def reset(key: str) -> None:
    get_redis().delete(f"rl:{key}")

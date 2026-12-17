"""Server-side sessions in Redis with idle and absolute expiry (FR-005).

The browser holds an opaque random token in an HttpOnly cookie. Redis stores
only the token's hash. Each request slides the idle timeout; the absolute
timeout cannot be extended.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from functools import lru_cache

import redis

from app.config import get_settings
from app.security.tokens import hash_token, new_token

SESSION_COOKIE = "cv_session"
CSRF_COOKIE = "cv_csrf"


@lru_cache
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


@dataclass
class SessionData:
    user_id: str
    tenant_id: str | None
    csrf: str
    created_at: float
    # "full" = fully authenticated; "mfa_enroll" = may only enrol MFA.
    stage: str = "full"
    session_id: str = field(default_factory=lambda: uuid.uuid4().hex)


def _key(token: str) -> str:
    return f"sess:{hash_token(token)}"


def _user_index(user_id: str) -> str:
    return f"user_sessions:{user_id}"


def create_session(
    user_id: uuid.UUID, tenant_id: uuid.UUID | None, stage: str = "full"
) -> tuple[str, SessionData]:
    settings = get_settings()
    token = new_token()
    data = SessionData(
        user_id=str(user_id),
        tenant_id=str(tenant_id) if tenant_id else None,
        csrf=new_token(),
        created_at=time.time(),
        stage=stage,
    )
    r = get_redis()
    ttl = settings.session_idle_timeout_minutes * 60
    pipe = r.pipeline()
    pipe.set(_key(token), json.dumps(asdict(data)), ex=ttl)
    pipe.sadd(_user_index(str(user_id)), hash_token(token))
    pipe.expire(_user_index(str(user_id)), settings.session_absolute_timeout_hours * 3600)
    pipe.execute()
    return token, data


def load_session(token: str) -> SessionData | None:
    """Return the session and slide its idle timeout, or None if expired."""
    settings = get_settings()
    r = get_redis()
    raw = r.get(_key(token))
    if not raw:
        return None
    data = SessionData(**json.loads(raw))
    age = time.time() - data.created_at
    max_age = settings.session_absolute_timeout_hours * 3600
    if age > max_age:
        destroy_session(token)
        return None
    idle = settings.session_idle_timeout_minutes * 60
    r.expire(_key(token), int(min(idle, max_age - age)) or 1)
    return data


def destroy_session(token: str) -> None:
    r = get_redis()
    raw = r.get(_key(token))
    if raw:
        r.srem(_user_index(json.loads(raw)["user_id"]), hash_token(token))
    r.delete(_key(token))


def destroy_user_sessions(user_id: uuid.UUID | str) -> int:
    """Revoke every session of a user (deactivation, password reset, role change)."""
    r = get_redis()
    index = _user_index(str(user_id))
    hashes = r.smembers(index)
    if hashes:
        r.delete(*[f"sess:{h}" for h in hashes])
    r.delete(index)
    return len(hashes)


def update_session(token: str, data: SessionData) -> None:
    r = get_redis()
    ttl = r.ttl(_key(token))
    if ttl and ttl > 0:
        r.set(_key(token), json.dumps(asdict(data)), ex=ttl)

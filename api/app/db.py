"""Database access with tenant context.

Tenant isolation is enforced twice:

1. The application filters by the caller's tenant.
2. PostgreSQL row-level security (RLS) policies only return rows whose
   ``tenant_id`` matches the transaction-local setting ``app.tenant_id``.

The API connects as ``cognivue_app``, a role that does not own the tables and
cannot bypass RLS. The context is re-applied at the start of every transaction,
so a commit in the middle of a request cannot drop it.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID | None
    is_platform: bool = False


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.database_url("app"),
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=10,
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def _apply_context(session: Session, connection) -> None:  # noqa: ANN001
    ctx: TenantContext | None = session.info.get("tenant_context")
    tenant = str(ctx.tenant_id) if ctx and ctx.tenant_id else ""
    platform = "on" if ctx and ctx.is_platform else "off"
    connection.execute(
        text(
            "SELECT set_config('app.tenant_id', :tenant, true),"
            " set_config('app.is_platform', :platform, true)"
        ),
        {"tenant": tenant, "platform": platform},
    )


@event.listens_for(Session, "after_begin")
def _after_begin(session: Session, _transaction, connection) -> None:  # noqa: ANN001
    _apply_context(session, connection)


def set_tenant_context(session: Session, ctx: TenantContext | None) -> None:
    """Set the tenant context for this session, applying it to any open transaction."""
    session.info["tenant_context"] = ctx
    if session.in_transaction():
        _apply_context(session, session.connection())


def get_db() -> Iterator[Session]:
    session = get_sessionmaker()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

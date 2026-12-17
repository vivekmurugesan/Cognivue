"""Audit trail writer (FSD §11.1).

Events are appended in the same database transaction as the action they
describe, through the SECURITY DEFINER function ``audit_append``. The
application role has no INSERT, UPDATE or DELETE privilege on the table.
"""

from __future__ import annotations

import ipaddress
import json
import uuid
from typing import Any

from fastapi import Request
from sqlalchemy import text
from sqlalchemy.orm import Session


def _valid_ip(value: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(value)) if value else None
    except ValueError:
        return None


def record(
    db: Session,
    *,
    action: str,
    tenant_id: uuid.UUID | None,
    actor_id: uuid.UUID | None = None,
    actor_type: str = "user",
    target_type: str | None = None,
    target_id: str | uuid.UUID | None = None,
    outcome: str = "success",
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> None:
    ip = user_agent = request_id = None
    if request is not None:
        ip = _valid_ip(request.client.host if request.client else None)
        user_agent = (request.headers.get("user-agent") or "")[:500] or None
        request_id = getattr(request.state, "request_id", None)
    db.execute(
        text(
            "SELECT audit_append(:tenant_id, :actor_type, :actor_id, :action, :target_type,"
            " :target_id, :outcome, CAST(:ip AS inet), :user_agent, :request_id,"
            " CAST(:details AS jsonb))"
        ),
        {
            "tenant_id": tenant_id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id) if target_id else None,
            "outcome": outcome,
            "ip": ip,
            "user_agent": user_agent,
            "request_id": request_id,
            "details": json.dumps(details or {}, default=str),
        },
    )

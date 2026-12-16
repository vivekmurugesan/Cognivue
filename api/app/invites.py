"""Shared invitation logic for organization admins and the platform admin."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import audit, mail
from app.config import get_settings
from app.models import Invitation, Tenant
from app.security.tokens import hash_token, new_token


def email_in_use(db: Session, email: str) -> bool:
    return bool(db.execute(text("SELECT auth_email_in_use(:e)"), {"e": email}).scalar())


def issue_invitation(
    db: Session,
    *,
    tenant: Tenant,
    email: str,
    roles: list[str],
    invited_by: uuid.UUID | None,
    request: Request,
) -> Invitation:
    if email_in_use(db, email):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This email already has an account or a pending invitation.",
        )
    settings = get_settings()
    token = new_token()
    invitation = Invitation(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=email,
        roles=roles,
        token_hash=hash_token(token),
        invited_by=invited_by,
        status="pending",
        expires_at=datetime.now(UTC) + timedelta(hours=settings.invitation_ttl_hours),
    )
    db.add(invitation)
    db.flush()
    audit.record(
        db,
        action="user.invitation.created",
        tenant_id=tenant.id,
        actor_id=invited_by,
        target_type="invitation",
        target_id=invitation.id,
        details={"email": email, "roles": roles},
        request=request,
    )
    _send(tenant, invitation, token)
    return invitation


def reissue_invitation(
    db: Session, *, tenant: Tenant, invitation: Invitation, actor_id: uuid.UUID, request: Request
) -> Invitation:
    if invitation.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Invitation is no longer pending")
    settings = get_settings()
    token = new_token()
    invitation.token_hash = hash_token(token)  # the old link stops working
    invitation.expires_at = datetime.now(UTC) + timedelta(hours=settings.invitation_ttl_hours)
    audit.record(
        db,
        action="user.invitation.resent",
        tenant_id=tenant.id,
        actor_id=actor_id,
        target_type="invitation",
        target_id=invitation.id,
        request=request,
    )
    _send(tenant, invitation, token)
    return invitation


def _send(tenant: Tenant, invitation: Invitation, token: str) -> None:
    settings = get_settings()
    mail.invitation_email(
        invitation.email,
        tenant.name,
        f"{settings.public_base_url}/accept-invitation?token={token}",
        settings.invitation_ttl_hours,
    )

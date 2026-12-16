"""Public invitation activation (FR-003). Tokens are single-use and time-limited."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.db import TenantContext, get_db, set_tenant_context
from app.models import Invitation, Tenant, User
from app.schemas import InvitationAccept, InvitationPreview
from app.security.passwords import hash_password, password_problems
from app.security.tokens import hash_token

router = APIRouter(prefix="/api/v1/invitations", tags=["invitations"])

INVALID = "This invitation link is invalid, expired or already used."


def _load_valid(db: Session, token: str) -> tuple[Invitation, Tenant | None]:
    row = db.execute(
        text("SELECT * FROM auth_invitation_by_token(:h)"), {"h": hash_token(token)}
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=INVALID)
    set_tenant_context(
        db, TenantContext(tenant_id=row.tenant_id, is_platform=row.tenant_id is None)
    )
    invitation = db.get(Invitation, row.invitation_id)
    tenant = db.get(Tenant, row.tenant_id) if row.tenant_id else None
    if (
        invitation is None
        or invitation.status != "pending"
        or invitation.expires_at <= datetime.now(UTC)
        or (tenant is not None and tenant.status != "active")
    ):
        raise HTTPException(status.HTTP_410_GONE, detail=INVALID)
    return invitation, tenant


@router.get("/{token}", response_model=InvitationPreview)
def preview_invitation(token: str, db: Session = Depends(get_db)):
    invitation, tenant = _load_valid(db, token)
    return InvitationPreview(
        email=invitation.email, organization=tenant.name if tenant else None, roles=invitation.roles
    )


@router.post("/{token}/accept", status_code=201)
def accept_invitation(
    token: str, body: InvitationAccept, request: Request, db: Session = Depends(get_db)
):
    invitation, tenant = _load_valid(db, token)
    problems = password_problems(body.password, invitation.email)
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(problems))
    now = datetime.now(UTC)
    user = User(
        tenant_id=invitation.tenant_id,
        email=invitation.email,
        full_name=body.full_name.strip(),
        roles=invitation.roles,
        status="active",
        password_hash=hash_password(body.password),
        password_changed_at=now,
    )
    db.add(user)
    invitation.status = "accepted"
    invitation.accepted_at = now
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="An account already exists for this email."
        ) from None
    audit.record(
        db,
        action="user.activated",
        tenant_id=invitation.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        details={"invitation_id": str(invitation.id), "roles": invitation.roles},
        request=request,
    )
    return {"status": "activated", "email": user.email}

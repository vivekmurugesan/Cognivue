"""Organization workspace: profile, user management and audit (FR-001/002, §6.1)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.deps import Principal, require_permission
from app.invites import issue_invitation, reissue_invitation
from app.models import AuditEvent, Invitation, User
from app.rbac import Permission, Role
from app.schemas import (
    AuditPage,
    InvitationCreate,
    InvitationOut,
    OrgSettings,
    OrgUpdate,
    TenantOut,
    UserDirectory,
    UserOut,
    UserUpdate,
)
from app.sessions import destroy_user_sessions

router = APIRouter(prefix="/api/v1/org", tags=["organization"])


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")


def _get_user(db: Session, principal: Principal, user_id: uuid.UUID) -> User:
    # RLS already hides other tenants' rows; the explicit check is defence in depth.
    user = db.get(User, user_id)
    if user is None or user.tenant_id != principal.tenant_id:
        raise _not_found()
    return user


def _get_invitation(db: Session, principal: Principal, invitation_id: uuid.UUID) -> Invitation:
    invitation = db.get(Invitation, invitation_id)
    if invitation is None or invitation.tenant_id != principal.tenant_id:
        raise _not_found()
    return invitation


def _active_admin_count(db: Session, principal: Principal) -> int:
    users = db.scalars(
        select(User).where(User.tenant_id == principal.tenant_id, User.status == "active")
    )
    return sum(1 for u in users if Role.ORG_ADMIN.value in u.roles)


# --- Profile ----------------------------------------------------------------
@router.get("", response_model=TenantOut)
def get_org(principal: Principal = Depends(require_permission(Permission.ORG_PROFILE_READ))):
    return principal.tenant


@router.patch("", response_model=TenantOut)
def update_org(
    body: OrgUpdate,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.ORG_PROFILE_MANAGE)),
    db: Session = Depends(get_db),
):
    tenant = principal.tenant
    changes: dict = {}
    if body.name is not None and body.name != tenant.name:
        changes["name"] = {"from": tenant.name, "to": body.name}
        tenant.name = body.name
    if body.settings is not None:
        before = OrgSettings.model_validate(tenant.settings or {}).model_dump()
        after = body.settings.model_dump()
        if before != after:
            changes["settings"] = {"from": before, "to": after}
            tenant.settings = after
    if changes:
        action = (
            "org.retention.changed"
            if "settings" in changes
            and (changes["settings"]["from"]["retention"] != changes["settings"]["to"]["retention"])
            else "org.profile.updated"
        )
        audit.record(
            db,
            action=action,
            tenant_id=tenant.id,
            actor_id=principal.user.id,
            target_type="tenant",
            target_id=tenant.id,
            details=changes,
            request=request,
        )
    db.flush()
    db.refresh(tenant)
    return tenant


# --- Users and invitations ----------------------------------------------------
@router.get("/users", response_model=UserDirectory)
def list_users(
    principal: Principal = Depends(require_permission(Permission.USERS_READ)),
    db: Session = Depends(get_db),
):
    users = db.scalars(
        select(User).where(User.tenant_id == principal.tenant_id).order_by(User.created_at)
    ).all()
    invitations = db.scalars(
        select(Invitation)
        .where(
            Invitation.tenant_id == principal.tenant_id,
            Invitation.status == "pending",
            Invitation.expires_at > datetime.now(UTC),
        )
        .order_by(Invitation.created_at)
    ).all()
    return UserDirectory(
        users=[UserOut.model_validate(u) for u in users],
        invitations=[InvitationOut.model_validate(i) for i in invitations],
    )


@router.post("/invitations", response_model=InvitationOut, status_code=201)
def invite_user(
    body: InvitationCreate,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_MANAGE)),
    db: Session = Depends(get_db),
):
    return issue_invitation(
        db,
        tenant=principal.tenant,
        email=body.email,
        roles=body.roles,
        invited_by=principal.user.id,
        request=request,
    )


@router.post("/invitations/{invitation_id}/resend", response_model=InvitationOut)
def resend_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_MANAGE)),
    db: Session = Depends(get_db),
):
    invitation = _get_invitation(db, principal, invitation_id)
    return reissue_invitation(
        db,
        tenant=principal.tenant,
        invitation=invitation,
        actor_id=principal.user.id,
        request=request,
    )


@router.post("/invitations/{invitation_id}/revoke", response_model=InvitationOut)
def revoke_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_MANAGE)),
    db: Session = Depends(get_db),
):
    invitation = _get_invitation(db, principal, invitation_id)
    if invitation.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Invitation is no longer pending")
    invitation.status = "revoked"
    audit.record(
        db,
        action="user.invitation.revoked",
        tenant_id=principal.tenant_id,
        actor_id=principal.user.id,
        target_type="invitation",
        target_id=invitation.id,
        request=request,
    )
    return invitation


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_MANAGE)),
    db: Session = Depends(get_db),
):
    user = _get_user(db, principal, user_id)
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.roles is not None and body.roles != sorted(user.roles):
        removing_admin = (
            Role.ORG_ADMIN.value in user.roles and Role.ORG_ADMIN.value not in body.roles
        )
        if removing_admin and user.status == "active" and _active_admin_count(db, principal) <= 1:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                detail="The organization must keep at least one active Organization Admin.",
            )
        audit.record(
            db,
            action="user.roles.changed",
            tenant_id=principal.tenant_id,
            actor_id=principal.user.id,
            target_type="user",
            target_id=user.id,
            details={"from": sorted(user.roles), "to": body.roles},
            request=request,
        )
        user.roles = body.roles
    db.flush()
    return user


def _set_status(
    db: Session, principal: Principal, user_id: uuid.UUID, new_status: str, request: Request
) -> User:
    user = _get_user(db, principal, user_id)
    if user.id == principal.user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="You cannot change your own status.")
    if user.status == new_status:
        return user
    if (
        new_status == "deactivated"
        and Role.ORG_ADMIN.value in user.roles
        and _active_admin_count(db, principal) <= 1
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="The organization must keep at least one active Organization Admin.",
        )
    user.status = new_status
    revoked = destroy_user_sessions(user.id) if new_status == "deactivated" else 0
    audit.record(
        db,
        action=f"user.{'deactivated' if new_status == 'deactivated' else 'reactivated'}",
        tenant_id=principal.tenant_id,
        actor_id=principal.user.id,
        target_type="user",
        target_id=user.id,
        details={"sessions_revoked": revoked},
        request=request,
    )
    db.flush()
    return user


@router.post("/users/{user_id}/deactivate", response_model=UserOut)
def deactivate_user(
    user_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_MANAGE)),
    db: Session = Depends(get_db),
):
    return _set_status(db, principal, user_id, "deactivated", request)


@router.post("/users/{user_id}/reactivate", response_model=UserOut)
def reactivate_user(
    user_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.USERS_MANAGE)),
    db: Session = Depends(get_db),
):
    return _set_status(db, principal, user_id, "active", request)


# --- Audit --------------------------------------------------------------------
@router.get("/audit", response_model=AuditPage)
def list_audit(
    request: Request,
    action: str | None = Query(default=None, max_length=64),
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_permission(Permission.AUDIT_READ)),
    db: Session = Depends(get_db),
):
    query = select(AuditEvent).where(AuditEvent.tenant_id == principal.tenant_id)
    if action:
        query = query.where(AuditEvent.action.startswith(action))
    if before_id:
        query = query.where(AuditEvent.id < before_id)
    events = db.scalars(query.order_by(AuditEvent.id.desc()).limit(limit)).all()
    # Viewing the audit log is itself an audited, support-relevant access.
    audit.record(
        db,
        action="audit.viewed",
        tenant_id=principal.tenant_id,
        actor_id=principal.user.id,
        details={"filter": action, "count": len(events)},
        request=request,
    )
    return AuditPage(events=events, next_before_id=events[-1].id if len(events) == limit else None)

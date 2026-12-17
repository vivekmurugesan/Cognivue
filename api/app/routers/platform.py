"""Platform Super Admin: tenant lifecycle and operational view (§6.1, FR-043).

Super Admins manage tenants and see operational counts, but have no access to a
tenant's users, candidates or content: RLS returns no tenant rows to a platform
context, and counts come from the aggregate-only ``platform_tenant_stats``.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.db import TenantContext, get_db, set_tenant_context
from app.deps import Principal, require_permission
from app.invites import issue_invitation
from app.models import AuditEvent, Tenant
from app.rbac import Permission, Role
from app.schemas import (
    AdminInvite,
    AuditPage,
    InvitationOut,
    OrgSettings,
    TenantCreate,
    TenantSummary,
)

router = APIRouter(prefix="/api/v1/platform", tags=["platform"])


def _stats(db: Session) -> dict[uuid.UUID, tuple[int, int]]:
    rows = db.execute(text("SELECT * FROM platform_tenant_stats()")).all()
    return {r.tenant_id: (r.active_users, r.pending_invitations) for r in rows}


def _summary(tenant: Tenant, stats: dict) -> TenantSummary:
    active, pending = stats.get(tenant.id, (0, 0))
    return TenantSummary.model_validate(tenant).model_copy(
        update={"active_users": active, "pending_invitations": pending}
    )


def _get_tenant(db: Session, tenant_id: uuid.UUID) -> Tenant:
    tenant = db.get(Tenant, tenant_id)
    if tenant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return tenant


@router.get("/tenants", response_model=list[TenantSummary])
def list_tenants(
    _principal: Principal = Depends(require_permission(Permission.PLATFORM_TENANTS_READ)),
    db: Session = Depends(get_db),
):
    stats = _stats(db)
    tenants = db.scalars(select(Tenant).order_by(Tenant.created_at)).all()
    return [_summary(t, stats) for t in tenants]


@router.post("/tenants", response_model=TenantSummary, status_code=201)
def create_tenant(
    body: TenantCreate,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.PLATFORM_TENANTS_MANAGE)),
    db: Session = Depends(get_db),
):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=body.name,
        slug=body.slug,
        segment=body.segment,
        plan_code=body.plan_code,
        status="active",
        settings=OrgSettings().model_dump(),
    )
    db.add(tenant)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Slug is already taken") from None
    audit.record(
        db,
        action="platform.tenant.created",
        tenant_id=None,
        actor_id=principal.user.id,
        target_type="tenant",
        target_id=tenant.id,
        details={"slug": tenant.slug, "segment": tenant.segment},
        request=request,
    )
    # Provision the first Organization Admin inside the new tenant's context.
    set_tenant_context(db, TenantContext(tenant_id=tenant.id, is_platform=True))
    audit.record(
        db,
        action="org.created",
        tenant_id=tenant.id,
        actor_id=principal.user.id,
        actor_type="platform",
        target_type="tenant",
        target_id=tenant.id,
        request=request,
    )
    issue_invitation(
        db,
        tenant=tenant,
        email=body.admin_email,
        roles=[Role.ORG_ADMIN.value],
        invited_by=principal.user.id,
        request=request,
    )
    return _summary(tenant, {tenant.id: (0, 1)})


def _set_status(
    db: Session, principal: Principal, tenant_id: uuid.UUID, new_status: str, request: Request
) -> TenantSummary:
    tenant = _get_tenant(db, tenant_id)
    if tenant.status != new_status:
        tenant.status = new_status
        audit.record(
            db,
            action=f"platform.tenant.{'suspended' if new_status == 'suspended' else 'reactivated'}",
            tenant_id=None,
            actor_id=principal.user.id,
            target_type="tenant",
            target_id=tenant.id,
            request=request,
        )
        db.flush()
    return _summary(tenant, _stats(db))


@router.post("/tenants/{tenant_id}/suspend", response_model=TenantSummary)
def suspend_tenant(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.PLATFORM_TENANTS_MANAGE)),
    db: Session = Depends(get_db),
):
    # Sessions of the tenant's users stop working immediately: every request
    # re-checks the tenant status.
    return _set_status(db, principal, tenant_id, "suspended", request)


@router.post("/tenants/{tenant_id}/reactivate", response_model=TenantSummary)
def reactivate_tenant(
    tenant_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.PLATFORM_TENANTS_MANAGE)),
    db: Session = Depends(get_db),
):
    return _set_status(db, principal, tenant_id, "active", request)


@router.post(
    "/tenants/{tenant_id}/admin-invitations", response_model=InvitationOut, status_code=201
)
def invite_tenant_admin(
    tenant_id: uuid.UUID,
    body: AdminInvite,
    request: Request,
    principal: Principal = Depends(require_permission(Permission.PLATFORM_TENANTS_MANAGE)),
    db: Session = Depends(get_db),
):
    tenant = _get_tenant(db, tenant_id)
    audit.record(
        db,
        action="platform.tenant.admin_invited",
        tenant_id=None,
        actor_id=principal.user.id,
        target_type="tenant",
        target_id=tenant.id,
        request=request,
    )
    set_tenant_context(db, TenantContext(tenant_id=tenant.id, is_platform=True))
    return issue_invitation(
        db,
        tenant=tenant,
        email=body.email,
        roles=[Role.ORG_ADMIN.value],
        invited_by=principal.user.id,
        request=request,
    )


@router.get("/audit", response_model=AuditPage)
def platform_audit(
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    _principal: Principal = Depends(require_permission(Permission.PLATFORM_AUDIT_READ)),
    db: Session = Depends(get_db),
):
    query = select(AuditEvent).where(AuditEvent.tenant_id.is_(None))
    if before_id:
        query = query.where(AuditEvent.id < before_id)
    events = db.scalars(query.order_by(AuditEvent.id.desc()).limit(limit)).all()
    return AuditPage(events=events, next_before_id=events[-1].id if len(events) == limit else None)

"""Request dependencies: authentication, CSRF, tenant context and permissions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db import TenantContext, get_db, set_tenant_context
from app.models import Tenant, User
from app.rbac import Permission, permissions_for
from app.security.tokens import constant_time_equals
from app.sessions import SESSION_COOKIE, SessionData, load_session

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_HEADER = "x-csrf-token"


@dataclass
class Principal:
    user: User
    tenant: Tenant | None
    session: SessionData
    token: str
    permissions: set[Permission]

    @property
    def tenant_id(self) -> uuid.UUID | None:
        return self.user.tenant_id

    @property
    def is_platform(self) -> bool:
        return self.user.tenant_id is None


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail)


def _resolve(request: Request, db: Session, allow_partial: bool) -> Principal:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise _unauthorized()
    session = load_session(token)
    if session is None:
        raise _unauthorized("Session expired")
    if request.method in UNSAFE_METHODS:
        header = request.headers.get(CSRF_HEADER, "")
        if not header or not constant_time_equals(header, session.csrf):
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid")
    if session.stage != "full" and not allow_partial:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="mfa_enrollment_required")

    tenant_id = uuid.UUID(session.tenant_id) if session.tenant_id else None
    set_tenant_context(db, TenantContext(tenant_id=tenant_id, is_platform=tenant_id is None))
    user = db.get(User, uuid.UUID(session.user_id))
    if user is None or user.status != "active" or user.tenant_id != tenant_id:
        raise _unauthorized()
    tenant = None
    if tenant_id is not None:
        tenant = db.get(Tenant, tenant_id)
        if tenant is None or tenant.status != "active":
            raise _unauthorized("Organization is not active")
    request.state.user_id = str(user.id)
    request.state.tenant_id = str(tenant_id) if tenant_id else None
    return Principal(
        user=user,
        tenant=tenant,
        session=session,
        token=token,
        permissions=permissions_for(user.roles),
    )


def get_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    """A fully authenticated user (MFA completed where required)."""
    return _resolve(request, db, allow_partial=False)


def get_principal_partial(request: Request, db: Session = Depends(get_db)) -> Principal:
    """An authenticated user who may still need to enrol MFA."""
    return _resolve(request, db, allow_partial=True)


class RequirePermission:
    """Route dependency enforcing one permission. ``permission`` is read by the RBAC tests."""

    def __init__(self, permission: Permission):
        self.permission = permission

    def __call__(self, principal: Principal = Depends(get_principal)) -> Principal:
        if self.permission not in principal.permissions:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Permission denied")
        return principal


def require_permission(permission: Permission) -> RequirePermission:
    return RequirePermission(permission)

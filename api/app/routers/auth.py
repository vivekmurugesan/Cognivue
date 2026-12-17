"""Organization-user authentication: login, logout, MFA, password reset (FR-003/004/005)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from app import audit, mail, ratelimit
from app.config import get_settings
from app.db import TenantContext, get_db, set_tenant_context
from app.deps import Principal, get_principal, get_principal_partial
from app.models import PasswordResetToken, Tenant, User
from app.rbac import permissions_for
from app.schemas import (
    LoginRequest,
    MfaCode,
    MfaDisable,
    MfaSetupResponse,
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    SessionOut,
    TenantOut,
    UserOut,
)
from app.security import totp
from app.security.passwords import hash_password, password_problems, verify_password
from app.security.tokens import hash_token, new_token
from app.sessions import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    create_session,
    destroy_session,
    destroy_user_sessions,
    get_redis,
    update_session,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

INVALID_CREDENTIALS = "Invalid email or password"


def _now() -> datetime:
    return datetime.now(UTC)


def _set_cookies(response: Response, token: str, csrf: str) -> None:
    settings = get_settings()
    max_age = settings.session_absolute_timeout_hours * 3600
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_cookies(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


def _verify_totp_once(user: User, code: str) -> bool:
    """Check a TOTP code and refuse to accept the same code twice (replay protection)."""
    if not user.mfa_secret or not totp.verify_code(totp.decrypt_secret(user.mfa_secret), code):
        return False
    normalized = code.strip().replace(" ", "")
    # A code is valid for at most ~90 s (current step +/- one); remember it that long.
    return bool(get_redis().set(f"mfa_used:{user.id}:{normalized}", 1, nx=True, ex=120))


def lookup_user_by_email(db: Session, email: str) -> User | None:
    """Find a user before the tenant is known, then load them under RLS."""
    row = db.execute(text("SELECT * FROM auth_user_by_email(:e)"), {"e": email}).first()
    if row is None:
        return None
    set_tenant_context(
        db, TenantContext(tenant_id=row.tenant_id, is_platform=row.tenant_id is None)
    )
    return db.get(User, row.user_id)


def _session_out(user: User, tenant: Tenant | None, stage: str) -> SessionOut:
    return SessionOut(
        user=UserOut.model_validate(user),
        tenant=TenantOut.model_validate(tenant) if tenant else None,
        permissions=sorted(p.value for p in permissions_for(user.roles)),
        stage=stage,
    )


@router.post("/login", response_model=SessionOut)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    ip = request.client.host if request.client else "unknown"
    window = settings.login_failure_window_minutes * 60
    email_key, ip_key = f"login:{body.email}", f"login-ip:{ip}"
    if ratelimit.is_limited(email_key, settings.login_max_failures) or ratelimit.is_limited(
        ip_key, settings.login_max_failures * 10
    ):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Try again later or reset your password.",
        )

    user = lookup_user_by_email(db, body.email)
    password_ok = verify_password(user.password_hash if user else None, body.password)
    tenant = db.get(Tenant, user.tenant_id) if user and user.tenant_id else None

    def fail(reason: str, detail: str = INVALID_CREDENTIALS, code: int = 401) -> HTTPException:
        ratelimit.hit(email_key, settings.login_max_failures, window)
        ratelimit.hit(ip_key, settings.login_max_failures * 10, window)
        audit.record(
            db,
            action="auth.login",
            outcome="failure",
            tenant_id=user.tenant_id if user else None,
            actor_id=user.id if user else None,
            actor_type="user" if user else "anonymous",
            target_type="user",
            target_id=user.id if user else None,
            details={"reason": reason, **({} if user else {"email": body.email})},
            request=request,
        )
        db.commit()
        return HTTPException(code, detail=detail)

    if user is None or not password_ok:
        raise fail("bad_credentials")
    if user.status != "active":
        raise fail("user_deactivated")
    if user.tenant_id is not None and (tenant is None or tenant.status != "active"):
        raise fail("tenant_suspended")

    if user.mfa_enabled:
        if not body.mfa_code:
            # Password was correct: ask for the second factor without counting a failure.
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="mfa_required")
        if not _verify_totp_once(user, body.mfa_code):
            raise fail("bad_mfa_code", detail="Invalid verification code")

    stage = "full"
    if not user.mfa_enabled and set(user.roles) & settings.mfa_roles:
        stage = "mfa_enroll"

    ratelimit.reset(email_key)
    user.last_login_at = _now()
    audit.record(
        db,
        action="auth.login",
        tenant_id=user.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        details={"stage": stage},
        request=request,
    )
    token, data = create_session(user.id, user.tenant_id, stage=stage)
    _set_cookies(response, token, data.csrf)
    return _session_out(user, tenant, stage)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    response: Response,
    principal: Principal = Depends(get_principal_partial),
    db: Session = Depends(get_db),
):
    destroy_session(principal.token)
    audit.record(
        db,
        action="auth.logout",
        tenant_id=principal.tenant_id,
        actor_id=principal.user.id,
        target_type="user",
        target_id=principal.user.id,
        request=request,
    )
    _clear_cookies(response)
    response.status_code = 204
    return response


@router.get("/session", response_model=SessionOut)
def current_session(principal: Principal = Depends(get_principal_partial)):
    return _session_out(principal.user, principal.tenant, principal.session.stage)


# --- Password reset (FR-004) -------------------------------------------------
@router.post("/password-reset/request", status_code=202)
def request_password_reset(
    body: PasswordResetRequest, request: Request, db: Session = Depends(get_db)
):
    """Always returns 202 so the response does not reveal whether the account exists."""
    settings = get_settings()
    if ratelimit.hit(f"pwreset:{body.email}", settings.password_reset_max_requests_per_hour, 3600):
        return {"status": "accepted"}
    user = lookup_user_by_email(db, body.email)
    if user is None or user.status != "active":
        return {"status": "accepted"}
    token = new_token()
    db.add(
        PasswordResetToken(
            tenant_id=user.tenant_id,
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=_now() + timedelta(minutes=settings.password_reset_ttl_minutes),
        )
    )
    audit.record(
        db,
        action="auth.password_reset.requested",
        tenant_id=user.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )
    db.commit()
    mail.password_reset_email(
        user.email,
        f"{settings.public_base_url}/reset-password?token={token}",
        settings.password_reset_ttl_minutes,
    )
    return {"status": "accepted"}


@router.post("/password-reset/confirm", status_code=204)
def confirm_password_reset(
    body: PasswordResetConfirm, request: Request, db: Session = Depends(get_db)
):
    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, detail="Reset link is invalid or expired")
    row = db.execute(
        text("SELECT * FROM auth_reset_by_token(:h)"), {"h": hash_token(body.token)}
    ).first()
    if row is None:
        raise invalid
    set_tenant_context(
        db, TenantContext(tenant_id=row.tenant_id, is_platform=row.tenant_id is None)
    )
    reset = db.get(PasswordResetToken, row.reset_id)
    if reset is None or reset.used_at is not None or reset.expires_at <= _now():
        raise invalid
    user = db.get(User, reset.user_id)
    if user is None or user.status != "active":
        raise invalid
    problems = password_problems(body.new_password, user.email)
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(problems))
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = _now()
    # Use this token and invalidate any other outstanding ones for the user.
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=_now())
    )
    revoked = destroy_user_sessions(user.id)
    ratelimit.reset(f"login:{user.email}")
    audit.record(
        db,
        action="auth.password_reset.completed",
        tenant_id=user.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        details={"sessions_revoked": revoked},
        request=request,
    )


@router.post("/password/change", status_code=204)
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    user = principal.user
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    problems = password_problems(body.new_password, user.email)
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=" ".join(problems))
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = _now()
    destroy_user_sessions(user.id)
    audit.record(
        db,
        action="auth.password_changed",
        tenant_id=user.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )
    # Keep the current browser signed in with a fresh session.
    token, data = create_session(user.id, user.tenant_id)
    _set_cookies(response, token, data.csrf)
    response.status_code = 204
    return response


# --- MFA (TOTP) ---------------------------------------------------------------
@router.post("/mfa/setup", response_model=MfaSetupResponse)
def mfa_setup(principal: Principal = Depends(get_principal_partial)):
    user = principal.user
    if user.mfa_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="MFA is already enabled")
    secret = totp.new_secret()
    user.mfa_secret = totp.encrypt_secret(secret)
    return MfaSetupResponse(secret=secret, otpauth_uri=totp.provisioning_uri(secret, user.email))


@router.post("/mfa/activate", response_model=SessionOut)
def mfa_activate(
    body: MfaCode,
    request: Request,
    principal: Principal = Depends(get_principal_partial),
    db: Session = Depends(get_db),
):
    user = principal.user
    if user.mfa_enabled or not user.mfa_secret:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Start MFA setup first")
    if not _verify_totp_once(user, body.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid verification code")
    user.mfa_enabled = True
    principal.session.stage = "full"
    update_session(principal.token, principal.session)
    audit.record(
        db,
        action="auth.mfa.enabled",
        tenant_id=user.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )
    return _session_out(user, principal.tenant, "full")


@router.post("/mfa/disable", status_code=204)
def mfa_disable(
    body: MfaDisable,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    user = principal.user
    if set(user.roles) & get_settings().mfa_roles:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="MFA is required for your role")
    if not user.mfa_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="MFA is not enabled")
    if not verify_password(user.password_hash, body.password) or not _verify_totp_once(
        user, body.code
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="Invalid password or code")
    user.mfa_enabled = False
    user.mfa_secret = None
    audit.record(
        db,
        action="auth.mfa.disabled",
        tenant_id=user.tenant_id,
        actor_id=user.id,
        target_type="user",
        target_id=user.id,
        request=request,
    )

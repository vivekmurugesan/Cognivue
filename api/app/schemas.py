"""Request and response schemas."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.rbac import TENANT_ROLES

SLUG_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _normalize_email(value: str) -> str:
    return value.strip().lower()


# Emails are stored and compared in lowercase.
Email = Annotated[EmailStr, AfterValidator(_normalize_email)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth -------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=256)
    mfa_code: str | None = Field(default=None, max_length=10)


class PasswordResetRequest(BaseModel):
    email: Email


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)


class MfaCode(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class MfaDisable(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(min_length=6, max_length=10)


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str


class UserOut(ORM):
    id: uuid.UUID
    tenant_id: uuid.UUID | None
    email: str
    full_name: str | None
    roles: list[str]
    status: str
    mfa_enabled: bool
    last_login_at: datetime | None
    created_at: datetime


class TenantOut(ORM):
    id: uuid.UUID
    name: str
    slug: str
    segment: str
    status: str
    plan_code: str | None
    settings: dict[str, Any]
    created_at: datetime


class SessionOut(BaseModel):
    user: UserOut
    tenant: TenantOut | None
    permissions: list[str]
    stage: str


# --- Invitations ------------------------------------------------------------
class InvitationCreate(BaseModel):
    email: Email
    roles: list[str] = Field(min_length=1)

    @field_validator("roles")
    @classmethod
    def _roles(cls, roles: list[str]) -> list[str]:
        unknown = set(roles) - {r.value for r in TENANT_ROLES}
        if unknown:
            raise ValueError(f"Unknown or not assignable roles: {sorted(unknown)}")
        return sorted(set(roles))


class InvitationOut(ORM):
    id: uuid.UUID
    email: str
    roles: list[str]
    status: str
    expires_at: datetime
    created_at: datetime


class InvitationPreview(BaseModel):
    email: str
    organization: str | None
    roles: list[str]


class InvitationAccept(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(max_length=256)


# --- Users ------------------------------------------------------------------
class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    roles: list[str] | None = Field(default=None, min_length=1)

    @field_validator("roles")
    @classmethod
    def _roles(cls, roles: list[str] | None) -> list[str] | None:
        if roles is None:
            return None
        return InvitationCreate._roles(roles)


class UserDirectory(BaseModel):
    users: list[UserOut]
    invitations: list[InvitationOut]


# --- Organization -----------------------------------------------------------
class Branding(BaseModel):
    primary_color: str | None = None
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("primary_color")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        if v is not None and not HEX_COLOR_RE.match(v):
            raise ValueError("Must be a hex colour like #1a2b3c")
        return v

    @field_validator("logo_url")
    @classmethod
    def _logo(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith("https://"):
            raise ValueError("Logo URL must use https://")
        return v


class Retention(BaseModel):
    candidate_data_days: int = Field(default=365, ge=30, le=3650)


class AiOptions(BaseModel):
    permitted_providers: list[str] = Field(default_factory=lambda: ["openai"])

    @field_validator("permitted_providers")
    @classmethod
    def _providers(cls, v: list[str]) -> list[str]:
        allowed = {"openai", "anthropic"}
        if set(v) - allowed:
            raise ValueError(f"Providers must be from {sorted(allowed)}")
        return sorted(set(v))


class OrgSettings(BaseModel):
    branding: Branding = Field(default_factory=Branding)
    retention: Retention = Field(default_factory=Retention)
    ai: AiOptions = Field(default_factory=AiOptions)


class OrgUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    settings: OrgSettings | None = None


# --- Platform ---------------------------------------------------------------
class TenantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=63)
    segment: str = Field(default="corporate", pattern="^(agency|corporate)$")
    plan_code: str | None = Field(default=None, max_length=64)
    admin_email: Email

    @field_validator("slug")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not SLUG_RE.match(v):
            raise ValueError("Use lowercase letters, digits and hyphens")
        return v


class AdminInvite(BaseModel):
    email: Email


class TenantSummary(TenantOut):
    active_users: int = 0
    pending_invitations: int = 0


class AuditEventOut(ORM):
    id: int
    seq: int
    occurred_at: datetime
    actor_type: str
    actor_id: uuid.UUID | None
    action: str
    target_type: str | None
    target_id: str | None
    outcome: str
    ip: Any | None
    request_id: str | None
    details: dict[str, Any]


class AuditPage(BaseModel):
    events: list[AuditEventOut]
    next_before_id: int | None

"""Test fixtures. Tests run inside the api test container against the Postgres
and Redis services from docker-compose.test.yml."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

import pyotp
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.db import TenantContext, get_sessionmaker, set_tenant_context
from app.models import Tenant, User
from app.schemas import OrgSettings
from app.security import totp
from app.security.passwords import hash_password
from app.sessions import get_redis

PASSWORD = "Correct-horse-battery-9"
TABLES = "audit_events, password_reset_tokens, user_invitations, users, tenants"


@pytest.fixture(scope="session")
def owner_engine():
    return create_engine(get_settings().database_url("owner"))


@pytest.fixture(scope="session", autouse=True)
def schema(owner_engine):
    with owner_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    command.upgrade(Config("alembic.ini"), "head")
    yield


@pytest.fixture(autouse=True)
def clean(owner_engine):
    yield
    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_no_truncate"))
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
        conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_no_truncate"))
    get_redis().flushdb()


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Capture outgoing email instead of sending it."""
    sent: list[dict] = []

    def fake_send(to: str, subject: str, body: str) -> None:
        sent.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr("app.mail.send_email", fake_send)
    return sent


def token_from(mail: dict) -> str:
    match = re.search(r"token=([A-Za-z0-9_\-]+)", mail["body"])
    assert match, mail["body"]
    return match.group(1)


@pytest.fixture
def app():
    from app.main import create_app

    return create_app()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def new_client(app):
    def make() -> TestClient:
        return TestClient(app)

    return make


@dataclass
class Account:
    id: uuid.UUID
    email: str
    tenant_id: uuid.UUID | None
    mfa_secret: str | None = None


class Factory:
    def tenant(self, slug: str | None = None, status: str = "active") -> uuid.UUID:
        slug = slug or f"t-{uuid.uuid4().hex[:8]}"
        with get_sessionmaker()() as db:
            set_tenant_context(db, TenantContext(tenant_id=None, is_platform=True))
            tenant = Tenant(
                id=uuid.uuid4(),
                name=slug.title(),
                slug=slug,
                status=status,
                settings=OrgSettings().model_dump(),
            )
            db.add(tenant)
            db.commit()
            return tenant.id

    def user(
        self,
        tenant_id: uuid.UUID | None,
        roles: list[str],
        email: str | None = None,
        status: str = "active",
        mfa: bool = False,
    ) -> Account:
        email = email or f"{'-'.join(roles)}-{uuid.uuid4().hex[:6]}@example.com"
        secret = totp.new_secret() if mfa else None
        with get_sessionmaker()() as db:
            set_tenant_context(
                db, TenantContext(tenant_id=tenant_id, is_platform=tenant_id is None)
            )
            user = User(
                id=uuid.uuid4(),
                tenant_id=tenant_id,
                email=email,
                full_name="Test User",
                roles=roles,
                status=status,
                password_hash=hash_password(PASSWORD),
                mfa_enabled=mfa,
                mfa_secret=totp.encrypt_secret(secret) if secret else None,
            )
            db.add(user)
            db.commit()
            return Account(id=user.id, email=email, tenant_id=tenant_id, mfa_secret=secret)

    def super_admin(self) -> Account:
        return self.user(None, ["super_admin"], mfa=True)


@pytest.fixture
def factory() -> Factory:
    return Factory()


def login(client: TestClient, account: Account, password: str = PASSWORD) -> dict:
    body = {"email": account.email, "password": password}
    if account.mfa_secret:
        body["mfa_code"] = pyotp.TOTP(account.mfa_secret).now()
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = client.cookies.get("cv_csrf")
    return response.json()


@pytest.fixture
def as_user(new_client):
    """Return a client logged in as the given account."""

    def make(account: Account) -> TestClient:
        c = new_client()
        login(c, account)
        return c

    return make

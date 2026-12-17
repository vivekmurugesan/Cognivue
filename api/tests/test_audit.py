"""§11.1: audit records are written for security events, are append-only and tamper-evident."""

import pytest
from sqlalchemy import create_engine, text

from app.audit_verifier import verify_all
from app.config import get_settings
from app.db import TenantContext, get_sessionmaker, set_tenant_context
from tests.conftest import PASSWORD


def _actions(owner_engine, tenant_id=None):
    with owner_engine.connect() as conn:
        if tenant_id is None:
            sql, params = "SELECT action FROM audit_events ORDER BY id", {}
        else:
            sql, params = (
                "SELECT action FROM audit_events WHERE tenant_id = :t ORDER BY id",
                {"t": tenant_id},
            )
        return conn.execute(text(sql), params).scalars().all()


def test_security_events_are_audited(client, as_user, factory, owner_engine):
    tenant = factory.tenant()
    admin_account = factory.user(tenant, ["org_admin"])
    client.post(
        "/api/v1/auth/login", json={"email": admin_account.email, "password": "wrong-pass-123"}
    )
    admin = as_user(admin_account)
    invitation = admin.post(
        "/api/v1/org/invitations", json={"email": "x@example.com", "roles": ["recruiter"]}
    ).json()
    admin.post(f"/api/v1/org/invitations/{invitation['id']}/revoke")
    target = factory.user(tenant, ["recruiter"])
    admin.patch(f"/api/v1/org/users/{target.id}", json={"roles": ["interviewer"]})
    admin.post(f"/api/v1/org/users/{target.id}/deactivate")
    admin.patch("/api/v1/org", json={"settings": {"retention": {"candidate_data_days": 90}}})
    admin.get("/api/v1/org/audit")
    admin.post("/api/v1/auth/logout")

    assert _actions(owner_engine, tenant) == [
        "auth.login",  # failure
        "auth.login",
        "user.invitation.created",
        "user.invitation.revoked",
        "user.roles.changed",
        "user.deactivated",
        "org.retention.changed",
        "audit.viewed",
        "auth.logout",
    ]


def test_failed_login_for_unknown_email_goes_to_platform_chain(client, owner_engine):
    client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": PASSWORD})
    with owner_engine.connect() as conn:
        row = conn.execute(text("SELECT chain_id, outcome, details FROM audit_events")).one()
    assert row.chain_id == "platform" and row.outcome == "failure"
    assert row.details["email"] == "ghost@example.com"


def test_app_role_cannot_modify_audit_rows(factory, client):
    tenant = factory.tenant()
    client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": PASSWORD})
    for sql in (
        "UPDATE audit_events SET action = 'x'",
        "DELETE FROM audit_events",
        "INSERT INTO audit_events (chain_id, seq, occurred_at, actor_type, action, outcome, prev_hash, hash)"
        " VALUES ('platform', 99, now(), 'x', 'x', 'x', 'x', 'x')",
        "TRUNCATE audit_events",
    ):
        with get_sessionmaker()() as db:
            set_tenant_context(db, TenantContext(tenant, is_platform=True))
            with pytest.raises(Exception, match="permission denied"):
                db.execute(text(sql))


def test_owner_cannot_update_or_delete_either(owner_engine, client):
    client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": PASSWORD})
    for sql in ("UPDATE audit_events SET action = 'x'", "DELETE FROM audit_events"):
        with owner_engine.begin() as conn, pytest.raises(Exception, match="append-only"):
            conn.execute(text(sql))


def test_cannot_write_to_another_tenants_chain(factory):
    a, b = factory.tenant(), factory.tenant()
    with get_sessionmaker()() as db:
        set_tenant_context(db, TenantContext(a))
        with pytest.raises(Exception, match="tenant mismatch"):
            db.execute(
                text(
                    "SELECT audit_append(:t, 'user', NULL, 'forged', NULL, NULL, 'success',"
                    " NULL, NULL, NULL, '{}'::jsonb)"
                ),
                {"t": b},
            )


def _auditor_engine():
    return create_engine(get_settings().database_url("auditor"))


def test_chain_verifies_and_detects_tampering(client, factory, as_user, owner_engine):
    tenant = factory.tenant()
    admin = as_user(factory.user(tenant, ["org_admin"]))
    for i in range(3):
        admin.patch("/api/v1/org", json={"name": f"Name {i}"})
    engine = _auditor_engine()
    assert verify_all(engine) is True

    with owner_engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_no_update"))
        conn.execute(
            text(
                'UPDATE audit_events SET details = \'{"name": "forged"}\' WHERE seq = 2 AND chain_id = :c'
            ),
            {"c": str(tenant)},
        )
        conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_no_update"))
    assert verify_all(engine) is False
    with engine.connect() as conn:
        row = conn.execute(text("SELECT * FROM audit_verify_chain(:c)"), {"c": str(tenant)}).one()
    assert row.valid is False and row.first_bad_seq == 2


def test_auditor_role_cannot_read_tables_directly():
    with _auditor_engine().connect() as conn, pytest.raises(Exception, match="permission denied"):
        conn.execute(text("SELECT * FROM users"))

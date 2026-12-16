"""FR-001: tenant A can never read or change tenant B's data, at the API and the database."""

import pytest
from sqlalchemy import text

from app.db import TenantContext, get_sessionmaker, set_tenant_context
from tests.conftest import token_from


@pytest.fixture
def world(factory, as_user, outbox):
    a, b = factory.tenant("tenant-a"), factory.tenant("tenant-b")
    admin_a = factory.user(a, ["org_admin"])
    admin_b = factory.user(b, ["org_admin"])
    user_b = factory.user(b, ["recruiter"])
    client_b = as_user(admin_b)
    invitation_b = client_b.post(
        "/api/v1/org/invitations", json={"email": "b-invite@example.com", "roles": ["recruiter"]}
    ).json()
    client_b.patch("/api/v1/org", json={"name": "Tenant B Renamed"})
    return {
        "a": a,
        "b": b,
        "client_a": as_user(admin_a),
        "client_b": client_b,
        "user_b": user_b,
        "invitation_b": invitation_b,
        "invite_token_b": token_from(outbox[-1]),
    }


def test_user_directory_only_shows_own_tenant(world):
    users = world["client_a"].get("/api/v1/org/users").json()
    assert all(u["tenant_id"] == str(world["a"]) for u in users["users"])
    assert users["invitations"] == []


@pytest.mark.parametrize(
    "method,path",
    [
        ("patch", "/api/v1/org/users/{user_b}"),
        ("post", "/api/v1/org/users/{user_b}/deactivate"),
        ("post", "/api/v1/org/users/{user_b}/reactivate"),
        ("post", "/api/v1/org/invitations/{invitation_b}/resend"),
        ("post", "/api/v1/org/invitations/{invitation_b}/revoke"),
    ],
)
def test_cross_tenant_ids_are_not_found(world, method, path):
    url = path.format(user_b=world["user_b"].id, invitation_b=world["invitation_b"]["id"])
    kwargs = {"json": {"full_name": "Hijacked"}} if method == "patch" else {}
    response = getattr(world["client_a"], method)(url, **kwargs)
    assert response.status_code == 404


def test_org_profile_is_own_tenant(world):
    assert world["client_a"].get("/api/v1/org").json()["id"] == str(world["a"])


def test_audit_log_is_tenant_scoped(world):
    events = world["client_a"].get("/api/v1/org/audit").json()["events"]
    assert events, "tenant A should see its own events"
    assert not any(e["action"] == "org.profile.updated" for e in events)
    assert not any(e["action"] == "user.invitation.created" for e in events)


def _rows(ctx: TenantContext | None, sql: str):
    with get_sessionmaker()() as db:
        set_tenant_context(db, ctx)
        return db.execute(text(sql)).all()


def test_rls_returns_only_context_tenant_rows(world):
    rows = _rows(TenantContext(world["a"]), "SELECT DISTINCT tenant_id FROM users")
    assert [r[0] for r in rows] == [world["a"]]
    rows = _rows(TenantContext(world["a"]), "SELECT id FROM tenants")
    assert [r[0] for r in rows] == [world["a"]]


def test_rls_without_context_returns_nothing(world):
    for table in ("users", "tenants", "user_invitations", "audit_events", "password_reset_tokens"):
        assert _rows(None, f"SELECT 1 FROM {table}") == [], table


def test_platform_context_sees_tenants_but_no_tenant_users(world):
    platform = TenantContext(None, is_platform=True)
    assert len(_rows(platform, "SELECT id FROM tenants")) == 2
    assert _rows(platform, "SELECT 1 FROM users WHERE tenant_id IS NOT NULL") == []
    assert _rows(platform, "SELECT 1 FROM user_invitations") == []


def test_rls_blocks_cross_tenant_writes(world):
    with get_sessionmaker()() as db:
        set_tenant_context(db, TenantContext(world["a"]))
        result = db.execute(
            text("UPDATE users SET full_name = 'pwned' WHERE id = :id"), {"id": world["user_b"].id}
        )
        assert result.rowcount == 0
        with pytest.raises(Exception, match="row-level security"):
            db.execute(
                text(
                    "INSERT INTO users (id, tenant_id, email, roles) VALUES "
                    "(gen_random_uuid(), :t, 'sneaky@example.com', ARRAY['recruiter'])"
                ),
                {"t": world["b"]},
            )


def test_app_role_cannot_bypass_rls(world):
    with get_sessionmaker()() as db:
        row = db.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).one()
    assert row == (False, False)

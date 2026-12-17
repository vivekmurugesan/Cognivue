"""§6.1 onboarding and FR-043: Super Admin manages tenants without seeing tenant content."""

import pytest

from tests.conftest import PASSWORD, token_from


@pytest.fixture
def platform(as_user, factory):
    return as_user(factory.super_admin())


def _create(platform, slug="new-org", admin_email="founder@neworg.example.com"):
    return platform.post(
        "/api/v1/platform/tenants",
        json={"name": "New Org", "slug": slug, "segment": "agency", "admin_email": admin_email},
    )


def test_onboarding_flow(platform, client, outbox):
    response = _create(platform)
    assert response.status_code == 201
    tenant = response.json()
    assert tenant["pending_invitations"] == 1

    token = token_from(outbox[-1])
    assert client.get(f"/api/v1/invitations/{token}").json()["roles"] == ["org_admin"]
    client.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": "Founder", "password": "Founder-password-1"},
    )
    session = client.post(
        "/api/v1/auth/login",
        json={"email": "founder@neworg.example.com", "password": "Founder-password-1"},
    ).json()
    assert session["tenant"]["id"] == tenant["id"]
    assert "users.manage" in session["permissions"]

    listed = {t["slug"]: t for t in platform.get("/api/v1/platform/tenants").json()}
    assert listed["new-org"]["active_users"] == 1


def test_slug_must_be_unique_and_valid(platform):
    assert _create(platform).status_code == 201
    assert _create(platform, admin_email="other@example.com").status_code == 409
    assert _create(platform, slug="Bad Slug!", admin_email="x@example.com").status_code == 422


def test_suspension_blocks_existing_sessions_and_logins(platform, as_user, factory, client):
    tenant = factory.tenant()
    account = factory.user(tenant, ["org_admin"])
    session = as_user(account)
    assert (
        platform.post(f"/api/v1/platform/tenants/{tenant}/suspend").json()["status"] == "suspended"
    )
    assert session.get("/api/v1/org").status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": account.email, "password": PASSWORD})
    assert login.status_code == 401
    platform.post(f"/api/v1/platform/tenants/{tenant}/reactivate")
    login = client.post("/api/v1/auth/login", json={"email": account.email, "password": PASSWORD})
    assert login.status_code == 200


def test_platform_admin_has_no_access_to_tenant_content(platform, factory):
    factory.user(factory.tenant(), ["org_admin"])
    assert platform.get("/api/v1/org/users").status_code == 403
    assert platform.get("/api/v1/org/audit").status_code == 403
    for tenant in platform.get("/api/v1/platform/tenants").json():
        assert "users" not in tenant and "email" not in tenant


def test_platform_audit_shows_tenant_lifecycle(platform):
    _create(platform)
    events = platform.get("/api/v1/platform/audit").json()["events"]
    assert "platform.tenant.created" in [e["action"] for e in events]


def test_extra_admin_invitation(platform, outbox):
    tenant = _create(platform).json()
    response = platform.post(
        f"/api/v1/platform/tenants/{tenant['id']}/admin-invitations",
        json={"email": "second-admin@example.com"},
    )
    assert response.status_code == 201
    assert outbox[-1]["to"] == "second-admin@example.com"

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from tests.conftest import PASSWORD, token_from


@pytest.fixture
def admin(as_user, factory):
    tenant = factory.tenant()
    return as_user(factory.user(tenant, ["org_admin"]))


def _invite(admin, email="new.person@example.com", roles=("recruiter",)):
    return admin.post("/api/v1/org/invitations", json={"email": email, "roles": list(roles)})


def _accept(client, token, password="Strong-password-123"):
    return client.post(
        f"/api/v1/invitations/{token}/accept",
        json={"full_name": "New Person", "password": password},
    )


def test_invite_and_activate(admin, client, outbox):
    response = _invite(admin, "New.Person@Example.com", ["recruiter", "interviewer"])
    assert response.status_code == 201
    assert response.json()["email"] == "new.person@example.com"
    token = token_from(outbox[-1])

    preview = client.get(f"/api/v1/invitations/{token}").json()
    assert preview["roles"] == ["interviewer", "recruiter"]
    assert _accept(client, token).status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "new.person@example.com", "password": "Strong-password-123"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["roles"] == ["interviewer", "recruiter"]


def test_invitation_token_cannot_be_reused(admin, client, outbox):
    _invite(admin)
    token = token_from(outbox[-1])
    assert _accept(client, token).status_code == 201
    assert _accept(client, token).status_code == 410


def test_expired_invitation_rejected(admin, client, outbox, owner_engine):
    _invite(admin)
    token = token_from(outbox[-1])
    with owner_engine.begin() as conn:
        conn.execute(
            text("UPDATE user_invitations SET expires_at = :t"),
            {"t": datetime.now(UTC) - timedelta(seconds=1)},
        )
    assert client.get(f"/api/v1/invitations/{token}").status_code == 410
    assert _accept(client, token).status_code == 410


def test_unknown_token_rejected(client):
    assert client.get("/api/v1/invitations/not-a-real-token-value").status_code == 404


def test_revoked_invitation_rejected(admin, client, outbox):
    invitation = _invite(admin).json()
    token = token_from(outbox[-1])
    assert admin.post(f"/api/v1/org/invitations/{invitation['id']}/revoke").status_code == 200
    assert _accept(client, token).status_code == 410


def test_resend_invalidates_previous_link(admin, client, outbox):
    invitation = _invite(admin).json()
    old_token = token_from(outbox[-1])
    admin.post(f"/api/v1/org/invitations/{invitation['id']}/resend")
    new_token = token_from(outbox[-1])
    assert old_token != new_token
    assert client.get(f"/api/v1/invitations/{old_token}").status_code == 404
    assert _accept(client, new_token).status_code == 201


def test_duplicate_email_rejected(admin, factory):
    existing = factory.user(factory.tenant(), ["recruiter"])
    assert _invite(admin, existing.email).status_code == 409
    assert _invite(admin, "dupe@example.com").status_code == 201
    assert _invite(admin, "dupe@example.com").status_code == 409


def test_cannot_invite_super_admin_or_unknown_roles(admin):
    assert _invite(admin, roles=["super_admin"]).status_code == 422
    assert _invite(admin, roles=["wizard"]).status_code == 422


def test_weak_password_rejected_on_activation(admin, client, outbox):
    _invite(admin, "weak@example.com")
    assert _accept(client, token_from(outbox[-1]), "weak@example.com").status_code == 422


def test_invited_user_cannot_login_before_activation(admin, client):
    _invite(admin, "pending@example.com")
    response = client.post(
        "/api/v1/auth/login", json={"email": "pending@example.com", "password": PASSWORD}
    )
    assert response.status_code == 401

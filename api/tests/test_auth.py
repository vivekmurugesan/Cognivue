import time

import pyotp
import pytest

from app.config import get_settings
from app.sessions import get_redis
from tests.conftest import PASSWORD, login


@pytest.fixture
def tenant(factory):
    return factory.tenant()


def test_login_success_sets_http_only_session_cookie(client, factory, tenant):
    user = factory.user(tenant, ["recruiter"])
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["stage"] == "full"
    assert body["user"]["email"] == user.email
    assert body["permissions"] == ["org.profile.read"]
    cookie_header = ",".join(response.headers.get_list("set-cookie"))
    assert "cv_session=" in cookie_header and "HttpOnly" in cookie_header.split("cv_csrf")[0]


def test_login_email_is_case_insensitive(client, factory, tenant):
    user = factory.user(tenant, ["recruiter"])
    response = client.post(
        "/api/v1/auth/login", json={"email": user.email.upper(), "password": PASSWORD}
    )
    assert response.status_code == 200


def test_login_failure_is_generic(client, factory, tenant):
    user = factory.user(tenant, ["recruiter"])
    wrong = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "nope-nope-nope"}
    )
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]


def test_login_lockout_after_repeated_failures(client, factory, tenant):
    user = factory.user(tenant, ["recruiter"])
    for _ in range(get_settings().login_max_failures):
        client.post(
            "/api/v1/auth/login", json={"email": user.email, "password": "wrong-password-x"}
        )
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 429


def test_deactivated_user_cannot_login(client, factory, tenant):
    user = factory.user(tenant, ["recruiter"], status="deactivated")
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 401


def test_suspended_tenant_cannot_login(client, factory):
    tenant = factory.tenant(status="suspended")
    user = factory.user(tenant, ["org_admin"])
    response = client.post("/api/v1/auth/login", json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 401


def test_session_endpoint_requires_login(client):
    assert client.get("/api/v1/auth/session").status_code == 401


def test_logout_invalidates_session(client, factory, tenant):
    login(client, factory.user(tenant, ["recruiter"]))
    assert client.get("/api/v1/auth/session").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    client.cookies.clear()
    assert client.get("/api/v1/auth/session").status_code == 401


def test_stolen_cookie_stops_working_after_logout(new_client, factory, tenant):
    client = new_client()
    login(client, factory.user(tenant, ["recruiter"]))
    stolen = client.cookies.get("cv_session")
    client.post("/api/v1/auth/logout")
    attacker = new_client()
    attacker.cookies.set("cv_session", stolen)
    assert attacker.get("/api/v1/auth/session").status_code == 401


def test_unsafe_requests_require_csrf_header(client, factory, tenant):
    login(client, factory.user(tenant, ["org_admin"]))
    client.headers.pop("X-CSRF-Token")
    response = client.patch("/api/v1/org", json={"name": "Renamed Org"})
    assert response.status_code == 403
    assert "CSRF" in response.json()["detail"]


def test_idle_session_expires(client, factory, tenant):
    login(client, factory.user(tenant, ["recruiter"]))
    r = get_redis()
    for key in r.scan_iter("sess:*"):
        r.delete(key)  # simulate idle-timeout expiry in Redis
    assert client.get("/api/v1/auth/session").status_code == 401


def test_absolute_session_lifetime_enforced(client, factory, tenant, monkeypatch):
    import json

    login(client, factory.user(tenant, ["recruiter"]))
    r = get_redis()
    for key in r.scan_iter("sess:*"):
        data = json.loads(r.get(key))
        data["created_at"] -= get_settings().session_absolute_timeout_hours * 3600 + 1
        r.set(key, json.dumps(data), ex=600)
    assert client.get("/api/v1/auth/session").status_code == 401


def test_deactivation_takes_effect_on_existing_session(as_user, factory, tenant):
    admin = as_user(factory.user(tenant, ["org_admin"]))
    target_account = factory.user(tenant, ["recruiter"])
    target = as_user(target_account)
    assert target.get("/api/v1/auth/session").status_code == 200
    assert admin.post(f"/api/v1/org/users/{target_account.id}/deactivate").status_code == 200
    assert target.get("/api/v1/auth/session").status_code == 401


# --- MFA -------------------------------------------------------------------------
def test_super_admin_must_enrol_mfa_before_anything_else(client, factory):
    admin = factory.user(None, ["super_admin"])
    body = client.post(
        "/api/v1/auth/login", json={"email": admin.email, "password": PASSWORD}
    ).json()
    assert body["stage"] == "mfa_enroll"
    client.headers["X-CSRF-Token"] = client.cookies.get("cv_csrf")
    assert client.get("/api/v1/platform/tenants").status_code == 403

    setup = client.post("/api/v1/auth/mfa/setup").json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    bad = client.post("/api/v1/auth/mfa/activate", json={"code": "000000"})
    assert bad.status_code == 400
    code = pyotp.TOTP(setup["secret"]).now()
    activated = client.post("/api/v1/auth/mfa/activate", json={"code": code})
    assert activated.json()["stage"] == "full"
    assert client.get("/api/v1/platform/tenants").status_code == 200


def test_mfa_code_required_when_enabled(client, factory):
    admin = factory.super_admin()
    response = client.post("/api/v1/auth/login", json={"email": admin.email, "password": PASSWORD})
    assert response.status_code == 401 and response.json()["detail"] == "mfa_required"
    response = client.post(
        "/api/v1/auth/login",
        json={"email": admin.email, "password": PASSWORD, "mfa_code": "123456"},
    )
    assert response.status_code == 401
    login(client, admin)


def test_mfa_code_cannot_be_replayed(new_client, factory):
    admin = factory.super_admin()
    code = pyotp.TOTP(admin.mfa_secret).now()
    body = {"email": admin.email, "password": PASSWORD, "mfa_code": code}
    assert new_client().post("/api/v1/auth/login", json=body).status_code == 200
    assert new_client().post("/api/v1/auth/login", json=body).status_code == 401


def test_mfa_secret_encrypted_at_rest(owner_engine, factory):
    from sqlalchemy import text

    admin = factory.super_admin()
    with owner_engine.connect() as conn:
        stored = conn.execute(
            text("SELECT mfa_secret FROM users WHERE id = :i"), {"i": admin.id}
        ).scalar()
    assert admin.mfa_secret not in stored


def test_optional_mfa_for_tenant_user(as_user, factory, tenant):
    account = factory.user(tenant, ["recruiter"])
    client = as_user(account)
    secret = client.post("/api/v1/auth/mfa/setup").json()["secret"]
    totp_ = pyotp.TOTP(secret)
    client.post("/api/v1/auth/mfa/activate", json={"code": totp_.now()})
    # A fresh code is needed: the activation code cannot be reused.
    response = client.post(
        "/api/v1/auth/mfa/disable",
        json={"password": PASSWORD, "code": totp_.at(int(time.time()) - 30)},
    )
    assert response.status_code == 204


def test_change_password_revokes_other_sessions(as_user, factory, tenant):
    account = factory.user(tenant, ["recruiter"])
    first, second = as_user(account), as_user(account)
    response = first.post(
        "/api/v1/auth/password/change",
        json={"current_password": PASSWORD, "new_password": "A-brand-new-password-7"},
    )
    assert response.status_code == 204
    first.headers["X-CSRF-Token"] = first.cookies.get("cv_csrf")
    assert first.get("/api/v1/auth/session").status_code == 200
    assert second.get("/api/v1/auth/session").status_code == 401

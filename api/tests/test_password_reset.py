from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from tests.conftest import PASSWORD, token_from

NEW_PASSWORD = "Completely-new-pass-42"


def _request(client, email):
    return client.post("/api/v1/auth/password-reset/request", json={"email": email})


def test_unknown_email_gets_same_response_and_no_email(client, outbox):
    response = _request(client, "nobody@example.com")
    assert response.status_code == 202
    assert outbox == []


def test_reset_flow_changes_password_and_revokes_sessions(client, as_user, factory, outbox):
    account = factory.user(factory.tenant(), ["recruiter"])
    existing = as_user(account)
    assert _request(client, account.email).status_code == 202
    token = token_from(outbox[-1])

    response = client.post(
        "/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 204
    assert existing.get("/api/v1/auth/session").status_code == 401

    old = client.post("/api/v1/auth/login", json={"email": account.email, "password": PASSWORD})
    assert old.status_code == 401
    new = client.post("/api/v1/auth/login", json={"email": account.email, "password": NEW_PASSWORD})
    assert new.status_code == 200


def test_reset_token_is_single_use(client, factory, outbox):
    account = factory.user(factory.tenant(), ["recruiter"])
    _request(client, account.email)
    token = token_from(outbox[-1])
    body = {"token": token, "new_password": NEW_PASSWORD}
    assert client.post("/api/v1/auth/password-reset/confirm", json=body).status_code == 204
    assert client.post("/api/v1/auth/password-reset/confirm", json=body).status_code == 400


def test_expired_reset_token_rejected(client, factory, outbox, owner_engine):
    account = factory.user(factory.tenant(), ["recruiter"])
    _request(client, account.email)
    token = token_from(outbox[-1])
    with owner_engine.begin() as conn:
        conn.execute(
            text("UPDATE password_reset_tokens SET expires_at = :t"),
            {"t": datetime.now(UTC) - timedelta(minutes=1)},
        )
    response = client.post(
        "/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert response.status_code == 400


def test_weak_password_rejected(client, factory, outbox):
    account = factory.user(factory.tenant(), ["recruiter"])
    _request(client, account.email)
    response = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token_from(outbox[-1]), "new_password": "short"},
    )
    assert response.status_code == 422


def test_reset_requests_are_rate_limited(client, factory, outbox):
    account = factory.user(factory.tenant(), ["recruiter"])
    for _ in range(5):
        _request(client, account.email)
    assert len(outbox) == 3


def test_reset_is_audited(client, factory, outbox, owner_engine):
    account = factory.user(factory.tenant(), ["recruiter"])
    _request(client, account.email)
    client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token_from(outbox[-1]), "new_password": NEW_PASSWORD},
    )
    with owner_engine.connect() as conn:
        actions = (
            conn.execute(
                text("SELECT action FROM audit_events WHERE actor_id = :u ORDER BY id"),
                {"u": account.id},
            )
            .scalars()
            .all()
        )
    assert actions == ["auth.password_reset.requested", "auth.password_reset.completed"]

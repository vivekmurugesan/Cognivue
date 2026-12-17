def test_live(client):
    response = client.get("/api/health/live")
    assert response.status_code == 200
    assert response.headers["X-Request-ID"]


def test_ready_reports_dependencies(client):
    body = client.get("/api/health/ready").json()
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["redis"] == "ok"


def test_metrics_exposed(client):
    client.get("/api/health/live")
    assert "cognivue_http_requests_total" in client.get("/metrics").text


def test_errors_do_not_leak_internals(app, client):
    @app.get("/api/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    response = TestClientNoRaise(app).get("/api/boom")
    assert response.status_code == 500
    assert "secret internal detail" not in response.text
    assert response.json()["request_id"]


def TestClientNoRaise(app):  # noqa: N802
    from fastapi.testclient import TestClient

    return TestClient(app, raise_server_exceptions=False)


def test_production_refuses_dev_secrets(monkeypatch):
    import pytest

    from app.config import Settings

    settings = Settings(environment="production", cookie_secure=True, enable_docs=False)
    # The test container is given the dev-only secrets, so this must fail.
    with pytest.raises(RuntimeError, match="dev-only"):
        settings.validate_for_environment()


def test_production_requires_secure_cookies(monkeypatch, tmp_path):
    import pytest

    from app.config import Settings

    secret = tmp_path / "s"
    secret.write_text("a-real-random-value")
    settings = Settings(
        environment="production",
        cookie_secure=False,
        enable_docs=True,
        db_app_password_file=str(secret),
        db_owner_password_file=str(secret),
        db_auditor_password_file=str(secret),
        redis_password_file=str(secret),
        mfa_encryption_key_file=str(secret),
        s3_secret_key_file=str(secret),
    )
    with pytest.raises(RuntimeError) as exc:
        settings.validate_for_environment()
    assert "COOKIE_SECURE" in str(exc.value) and "ENABLE_DOCS" in str(exc.value)
    assert "dev-only" not in str(exc.value)

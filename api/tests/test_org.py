import pytest


@pytest.fixture
def setup(as_user, factory):
    tenant = factory.tenant()
    admin_account = factory.user(tenant, ["org_admin"])
    return {"tenant": tenant, "admin_account": admin_account, "admin": as_user(admin_account)}


def test_update_profile_and_settings(setup):
    response = setup["admin"].patch(
        "/api/v1/org",
        json={
            "name": "Renamed Org",
            "settings": {
                "branding": {
                    "primary_color": "#123abc",
                    "logo_url": "https://cdn.example.com/l.png",
                },
                "retention": {"candidate_data_days": 180},
                "ai": {"permitted_providers": ["openai", "anthropic"]},
            },
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Renamed Org"
    assert body["settings"]["retention"]["candidate_data_days"] == 180


@pytest.mark.parametrize(
    "settings",
    [
        {"branding": {"primary_color": "red"}},
        {"branding": {"logo_url": "http://insecure.example.com/x.png"}},
        {"retention": {"candidate_data_days": 5}},
        {"ai": {"permitted_providers": ["some-other-llm"]}},
    ],
)
def test_invalid_settings_rejected(setup, settings):
    assert setup["admin"].patch("/api/v1/org", json={"settings": settings}).status_code == 422


def test_last_admin_cannot_be_removed_or_deactivated(setup, factory, as_user):
    admin, account = setup["admin"], setup["admin_account"]
    response = admin.patch(f"/api/v1/org/users/{account.id}", json={"roles": ["recruiter"]})
    assert response.status_code == 409

    second = factory.user(setup["tenant"], ["org_admin"])
    second_client = as_user(second)
    assert second_client.post(f"/api/v1/org/users/{account.id}/deactivate").status_code == 200
    assert admin.get("/api/v1/org").status_code == 401  # deactivated mid-session
    assert (
        second_client.patch(
            f"/api/v1/org/users/{second.id}", json={"roles": ["recruiter"]}
        ).status_code
        == 409
    )


def test_cannot_deactivate_self(setup):
    response = setup["admin"].post(f"/api/v1/org/users/{setup['admin_account'].id}/deactivate")
    assert response.status_code == 409


def test_role_change_applies_immediately(setup, factory, as_user):
    account = factory.user(setup["tenant"], ["recruiter"])
    client = as_user(account)
    assert client.get("/api/v1/org/users").status_code == 403
    setup["admin"].patch(f"/api/v1/org/users/{account.id}", json={"roles": ["org_admin"]})
    assert client.get("/api/v1/org/users").status_code == 200


def test_support_role_can_read_audit_but_not_manage_users(setup, factory, as_user):
    support = as_user(factory.user(setup["tenant"], ["support"]))
    assert support.get("/api/v1/org/audit").status_code == 200
    assert support.get("/api/v1/org/users").status_code == 403

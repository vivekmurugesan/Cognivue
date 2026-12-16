"""FR-002: every route declares its access rule, and each role gets exactly its permissions."""

import pytest
from fastapi.routing import APIRoute

from app.deps import RequirePermission, get_principal, get_principal_partial
from app.rbac import ROLE_PERMISSIONS, Permission, Role

PUBLIC = {
    ("GET", "/api/health/live"),
    ("GET", "/api/health/ready"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/password-reset/request"),
    ("POST", "/api/v1/auth/password-reset/confirm"),
    ("GET", "/api/v1/invitations/{token}"),
    ("POST", "/api/v1/invitations/{token}/accept"),
}
SELF_SERVICE = {
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/auth/session"),
    ("POST", "/api/v1/auth/password/change"),
    ("POST", "/api/v1/auth/mfa/setup"),
    ("POST", "/api/v1/auth/mfa/activate"),
    ("POST", "/api/v1/auth/mfa/disable"),
}
DUMMY = {
    "user_id": "00000000-0000-0000-0000-000000000000",
    "invitation_id": "00000000-0000-0000-0000-000000000000",
    "tenant_id": "00000000-0000-0000-0000-000000000000",
}


def _access_rule(route: APIRoute):
    perms, authenticated = set(), False
    for dep in route.dependant.dependencies:
        if isinstance(dep.call, RequirePermission):
            perms.add(dep.call.permission)
        if dep.call in (get_principal, get_principal_partial):
            authenticated = True
    return perms, authenticated


def _flatten(routes):
    """Yield APIRoutes, descending into routers included with include_router()."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _flatten(route.original_router.routes)
        elif hasattr(route, "routes"):
            yield from _flatten(route.routes)


def _routes(app):
    for route in _flatten(app.routes):
        if route.include_in_schema:
            for method in route.methods - {"HEAD"}:
                yield method, route


def test_route_discovery_finds_the_api(app):
    paths = {route.path for _, route in _routes(app)}
    assert {"/api/v1/auth/login", "/api/v1/org/users", "/api/v1/platform/tenants"} <= paths
    assert len(paths) >= 20


def _permission_routes(app):
    return [
        (m, r.path, next(iter(_access_rule(r)[0]))) for m, r in _routes(app) if _access_rule(r)[0]
    ]


def test_every_route_has_an_explicit_access_rule(app):
    unclassified = []
    for method, route in _routes(app):
        perms, authenticated = _access_rule(route)
        key = (method, route.path)
        if key in PUBLIC:
            assert not perms and not authenticated, f"{key} is listed public but requires auth"
        elif key in SELF_SERVICE:
            assert authenticated and not perms, key
        elif len(perms) != 1:
            unclassified.append(key)
    assert not unclassified, f"Routes without exactly one permission: {unclassified}"


def test_every_permission_is_used(app):
    used = {p for _, _, p in _permission_routes(app)}
    assert used == set(Permission)


@pytest.mark.parametrize("role", list(Role))
def test_role_permission_matrix(role, app, factory, as_user):
    tenant = None if role is Role.SUPER_ADMIN else factory.tenant()
    account = (
        factory.super_admin() if role is Role.SUPER_ADMIN else factory.user(tenant, [role.value])
    )
    client = as_user(account)
    allowed = ROLE_PERMISSIONS[role]
    for method, path, permission in _permission_routes(app):
        response = client.request(method, path.format(**DUMMY), json={})
        if permission in allowed:
            assert response.status_code != 403, f"{role} denied {method} {path}"
        else:
            assert response.status_code == 403, f"{role} allowed {method} {path}"


def test_anonymous_gets_401_on_every_protected_route(app, client):
    for method, route in _routes(app):
        if (method, route.path) in PUBLIC:
            continue
        response = client.request(method, route.path.format(**DUMMY, token="x"), json={})
        assert response.status_code == 401, (method, route.path)

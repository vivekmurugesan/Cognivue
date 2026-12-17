"""Roles and permissions (FR-002).

Every protected route declares exactly one permission with
``require_permission``. The role-permission matrix lives here so it can be
reviewed in one place and is exercised by tests/test_rbac_matrix.py.
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    SUPER_ADMIN = "super_admin"
    ORG_ADMIN = "org_admin"
    RECRUITER = "recruiter"
    ASSESSMENT_AUTHOR = "assessment_author"
    INTERVIEWER = "interviewer"
    SUPPORT = "support"


TENANT_ROLES = {r for r in Role if r is not Role.SUPER_ADMIN}


class Permission(StrEnum):
    # Platform (Super Admin) permissions.
    PLATFORM_TENANTS_READ = "platform.tenants.read"
    PLATFORM_TENANTS_MANAGE = "platform.tenants.manage"
    PLATFORM_AUDIT_READ = "platform.audit.read"
    # Organization permissions.
    ORG_PROFILE_READ = "org.profile.read"
    ORG_PROFILE_MANAGE = "org.profile.manage"
    USERS_READ = "users.read"
    USERS_MANAGE = "users.manage"
    AUDIT_READ = "audit.read"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.SUPER_ADMIN: frozenset(
        {
            Permission.PLATFORM_TENANTS_READ,
            Permission.PLATFORM_TENANTS_MANAGE,
            Permission.PLATFORM_AUDIT_READ,
        }
    ),
    Role.ORG_ADMIN: frozenset(
        {
            Permission.ORG_PROFILE_READ,
            Permission.ORG_PROFILE_MANAGE,
            Permission.USERS_READ,
            Permission.USERS_MANAGE,
            Permission.AUDIT_READ,
        }
    ),
    Role.RECRUITER: frozenset({Permission.ORG_PROFILE_READ}),
    Role.ASSESSMENT_AUTHOR: frozenset({Permission.ORG_PROFILE_READ}),
    Role.INTERVIEWER: frozenset({Permission.ORG_PROFILE_READ}),
    Role.SUPPORT: frozenset({Permission.ORG_PROFILE_READ, Permission.AUDIT_READ}),
}


def permissions_for(roles: list[str] | set[str]) -> set[Permission]:
    result: set[Permission] = set()
    for role in roles:
        try:
            result |= ROLE_PERMISSIONS[Role(role)]
        except ValueError:
            continue
    return result

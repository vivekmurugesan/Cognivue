"""Operational commands, run as one-off containers:

docker compose run --rm api python -m app.cli create-super-admin --email ops@example.com
docker compose run --rm api python -m app.cli seed-dev
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from pathlib import Path

from sqlalchemy import text

from app import audit
from app.config import get_settings
from app.db import TenantContext, get_sessionmaker, set_tenant_context
from app.models import Tenant, User
from app.rbac import Role
from app.schemas import OrgSettings
from app.security.passwords import hash_password, password_problems

DEV_PASSWORD = "Cognivue-dev-123!"


def _create_user(db, *, email: str, password: str, tenant_id, roles: list[str], name: str) -> User:
    existing = db.execute(text("SELECT * FROM auth_user_by_email(:e)"), {"e": email}).first()
    if existing:
        print(f"  exists: {email}")
        set_tenant_context(
            db, TenantContext(tenant_id=existing.tenant_id, is_platform=existing.tenant_id is None)
        )
        return db.get(User, existing.user_id)
    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=email.lower(),
        full_name=name,
        roles=roles,
        status="active",
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()
    audit.record(
        db,
        action="user.created_by_cli",
        tenant_id=tenant_id,
        actor_type="system",
        target_type="user",
        target_id=user.id,
        details={"roles": roles},
    )
    print(f"  created: {email} ({', '.join(roles)})")
    return user


def create_super_admin(email: str, password_file: str | None) -> int:
    if password_file:
        password = Path(password_file).read_text().strip()
    else:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match", file=sys.stderr)
            return 1
    problems = password_problems(password, email)
    if problems:
        print(" ".join(problems), file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        set_tenant_context(db, TenantContext(tenant_id=None, is_platform=True))
        _create_user(
            db,
            email=email,
            password=password,
            tenant_id=None,
            roles=[Role.SUPER_ADMIN.value],
            name="Platform Admin",
        )
        db.commit()
    print("Done. MFA enrolment is required at first sign-in.")
    return 0


def seed_dev() -> int:
    """Create demo data with a known password. Refuses to run outside development."""
    if get_settings().environment != "development":
        print("seed-dev only runs when ENVIRONMENT=development", file=sys.stderr)
        return 1
    with get_sessionmaker()() as db:
        set_tenant_context(db, TenantContext(tenant_id=None, is_platform=True))
        _create_user(
            db,
            email="superadmin@cognivue.example.com",
            password=DEV_PASSWORD,
            tenant_id=None,
            roles=[Role.SUPER_ADMIN.value],
            name="Platform Admin",
        )
        for slug, name, segment, prefix in (
            ("acme-talent", "Acme Talent Partners", "agency", "acme"),
            ("globex", "Globex Engineering", "corporate", "globex"),
        ):
            tenant = db.execute(text("SELECT id FROM tenants WHERE slug = :s"), {"s": slug}).first()
            if tenant is None:
                tenant_obj = Tenant(
                    id=uuid.uuid4(),
                    name=name,
                    slug=slug,
                    segment=segment,
                    plan_code="pilot",
                    status="active",
                    settings=OrgSettings().model_dump(),
                )
                db.add(tenant_obj)
                db.flush()
                tenant_id = tenant_obj.id
                print(f"tenant created: {name}")
            else:
                tenant_id = tenant.id
                print(f"tenant exists: {name}")
            set_tenant_context(db, TenantContext(tenant_id=tenant_id))
            for role, label in (
                (Role.ORG_ADMIN, "Org Admin"),
                (Role.RECRUITER, "Recruiter"),
                (Role.ASSESSMENT_AUTHOR, "Assessment Author"),
                (Role.INTERVIEWER, "Interviewer"),
                (Role.SUPPORT, "Support"),
            ):
                _create_user(
                    db,
                    email=f"{role.value.replace('_', '-')}@{prefix}.example.com",
                    password=DEV_PASSWORD,
                    tenant_id=tenant_id,
                    roles=[role.value],
                    name=f"{name.split()[0]} {label}",
                )
            set_tenant_context(db, TenantContext(tenant_id=None, is_platform=True))
        db.commit()
    print(f"\nAll demo accounts use the password: {DEV_PASSWORD}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-super-admin")
    p.add_argument("--email", required=True)
    p.add_argument("--password-file", help="Read the password from a file (e.g. a Docker secret)")
    sub.add_parser("seed-dev")
    args = parser.parse_args(argv)
    if args.command == "create-super-admin":
        return create_super_admin(args.email.strip().lower(), args.password_file)
    return seed_dev()


if __name__ == "__main__":
    raise SystemExit(main())

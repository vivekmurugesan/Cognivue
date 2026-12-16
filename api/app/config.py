"""Runtime configuration.

Values come from environment variables. Secrets are read from files (Docker /
Compose secrets mounted under /run/secrets) via the ``*_FILE`` variables so
that no secret is ever baked into an image or a compose file.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Values shipped in docker/dev-secrets. The API refuses to start with these
# outside development.
DEV_SECRET_MARKER = "dev-only"


def _read_secret(path: str | None, fallback: str | None = None) -> str | None:
    if path and Path(path).is_file():
        return Path(path).read_text().strip()
    return fallback


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", case_sensitive=False)

    environment: str = "development"  # development | test | staging | production
    app_name: str = "Cognivue"
    public_base_url: str = "http://localhost:8080"
    log_level: str = "INFO"

    # Database: the API connects as the restricted application role.
    db_host: str = "postgres"
    db_port: int = 5432
    db_name: str = "cognivue"
    db_app_user: str = "cognivue_app"
    db_app_password_file: str | None = "/run/secrets/db_app_password"
    db_owner_user: str = "cognivue_owner"
    db_owner_password_file: str | None = "/run/secrets/db_owner_password"
    db_auditor_user: str = "cognivue_auditor"
    db_auditor_password_file: str | None = "/run/secrets/db_auditor_password"

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password_file: str | None = "/run/secrets/redis_password"

    # Object storage (S3-compatible).
    s3_endpoint_url: str | None = "http://object-storage:8333"
    s3_bucket: str = "cognivue-artifacts"
    s3_access_key: str = "cognivue"
    s3_secret_key_file: str | None = "/run/secrets/s3_secret_key"

    # Email.
    smtp_host: str = "mailer"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password_file: str | None = None
    smtp_starttls: bool = False
    mail_from: str = "Cognivue <no-reply@cognivue.local>"

    # Sessions and auth.
    session_idle_timeout_minutes: int = 30
    session_absolute_timeout_hours: int = 12
    cookie_secure: bool = False
    invitation_ttl_hours: int = 72
    password_reset_ttl_minutes: int = 30
    login_max_failures: int = 5
    login_failure_window_minutes: int = 15
    password_reset_max_requests_per_hour: int = 3
    mfa_required_roles: str = "super_admin"  # comma separated
    mfa_issuer: str = "Cognivue"
    mfa_encryption_key_file: str | None = "/run/secrets/mfa_encryption_key"

    # Observability.
    otel_exporter_otlp_endpoint: str | None = None
    enable_docs: bool = True

    # Audit verifier.
    audit_verify_interval_seconds: int = 300
    audit_metrics_port: int = 9101

    @property
    def redis_url(self) -> str:
        password = self.secret("redis_password")
        return f"redis://:{password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def is_production_like(self) -> bool:
        return self.environment in {"staging", "production"}

    @property
    def mfa_roles(self) -> set[str]:
        return {r.strip() for r in self.mfa_required_roles.split(",") if r.strip()}

    def secret(self, name: str) -> str:
        value = _read_secret(getattr(self, f"{name}_file"), os.environ.get(name.upper()))
        if not value:
            raise RuntimeError(f"Secret '{name}' is not configured")
        return value

    def database_url(self, role: str = "app") -> str:
        user = getattr(self, f"db_{role}_user")
        password = self.secret(f"db_{role}_password")
        return (
            f"postgresql+psycopg://{user}:{password}@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    def validate_for_environment(self) -> None:
        """Fail fast when dev-only secrets or insecure settings reach staging/production."""
        if not self.is_production_like:
            return
        problems = []
        # Each service only receives the secrets it needs, so check the ones present.
        for name in (
            "db_app_password",
            "db_owner_password",
            "db_auditor_password",
            "mfa_encryption_key",
            "redis_password",
            "s3_secret_key",
        ):
            value = _read_secret(getattr(self, f"{name}_file"), os.environ.get(name.upper()))
            if value and DEV_SECRET_MARKER in value:
                problems.append(f"{name} uses a dev-only value")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true")
        if self.enable_docs:
            problems.append("ENABLE_DOCS must be false")
        if problems:
            raise RuntimeError("Unsafe configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()

"""Liveness/readiness probes used by Docker HEALTHCHECK and Compose depends_on."""

from __future__ import annotations

import logging

import boto3
from botocore.config import Config
from fastapi import APIRouter, Response
from sqlalchemy import text

from app.config import get_settings
from app.db import get_engine
from app.sessions import get_redis

router = APIRouter(prefix="/api/health", tags=["health"])
log = logging.getLogger(__name__)


@router.get("/live")
def live():
    return {"status": "ok"}


def _check_db() -> bool:
    with get_engine().connect() as conn:
        return conn.execute(text("SELECT 1")).scalar() == 1


def _check_redis() -> bool:
    return bool(get_redis().ping())


def _check_storage() -> bool:
    settings = get_settings()
    if not settings.s3_endpoint_url:
        return True
    client = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.secret("s3_secret_key"),
        region_name="us-east-1",
        config=Config(connect_timeout=2, read_timeout=2, retries={"max_attempts": 1}),
    )
    client.head_bucket(Bucket=settings.s3_bucket)
    return True


@router.get("/ready")
def ready(response: Response):
    checks = {}
    for name, fn in (("database", _check_db), ("redis", _check_redis), ("storage", _check_storage)):
        try:
            checks[name] = "ok" if fn() else "fail"
        except Exception:  # noqa: BLE001 - report, never raise from a probe
            log.warning("readiness_check_failed", extra={"check": name}, exc_info=True)
            checks[name] = "fail"
    healthy = all(v == "ok" for v in checks.values())
    response.status_code = 200 if healthy else 503
    return {"status": "ok" if healthy else "degraded", "checks": checks}

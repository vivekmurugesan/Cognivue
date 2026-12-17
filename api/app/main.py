"""Cognivue API application."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.config import get_settings
from app.observability import RequestContextMiddleware, configure_logging, configure_tracing
from app.routers import auth, health, invitations, org, platform

log = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_for_environment()
    configure_logging()

    app = FastAPI(
        title="Cognivue API",
        version="0.1.0",
        docs_url="/api/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.enable_docs else None,
    )
    app.add_middleware(RequestContextMiddleware)

    for module in (health, auth, invitations, org, platform):
        app.include_router(module.router)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        # Served on the internal network only; the edge proxy does not route /metrics.
        return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):  # noqa: ARG001
        # Never expose stack traces or internals to clients (FSD §12.1).
        log.exception(
            "unhandled_error", extra={"request_id": getattr(request.state, "request_id", None)}
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Something went wrong. Please try again.",
                "request_id": getattr(request.state, "request_id", None),
            },
        )

    configure_tracing(app)
    return app


app = create_app()

# ADR 0001: Technology stack

**Status:** Proposed

## Context

The plan proposed a TypeScript front end, a Node or Python backend, PostgreSQL,
Redis and S3-compatible storage. Later phases need an AI gateway, an evaluation
service and test execution orchestration, where the Python AI and data ecosystem
is strongest.

## Decision

- **API:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2.
- **Web:** React 19, TypeScript, Vite, React Router. Plain CSS (no UI framework yet).
- **Data:** PostgreSQL 16 (system of record), Redis 7 (sessions, rate limits, queues later).
- **Testing:** pytest against real Postgres/Redis containers; Vitest + Testing
  Library; Playwright for browser journeys.
- **Dependencies are locked** (`api/requirements.txt` compiled with pip-tools,
  `web/package-lock.json`).

## Consequences

- One backend language for the API, AI gateway and evaluation services.
- The front end is a static bundle served by nginx; there is no server-side rendering.

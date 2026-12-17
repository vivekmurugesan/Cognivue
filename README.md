# Cognivue

AI-assisted technical talent assessment platform. See the
[implementation plan](docs/IMPLEMENTATION_PLAN.md) for scope and phases.

**Status:** Phase 0 (foundations) and Phase 1 (identity, tenancy, RBAC and audit)
are built. Assessment authoring (Phase 2) is next. See
[docs/status.md](docs/status.md).

## Quick start

Everything runs in Docker. The only requirement is Docker with Compose v2.24+.

```bash
docker compose up -d --build
```

Open <http://localhost:8080> and sign in with a demo account (password
`Cognivue-dev-123!`):

| Account | Role |
|---|---|
| `superadmin@cognivue.example.com` | Platform Super Admin (enrols MFA on first sign-in) |
| `org-admin@acme.example.com` | Organization Admin, Acme Talent Partners |
| `recruiter@acme.example.com` | Recruiter |
| `assessment-author@acme.example.com` | Assessment Author |
| `interviewer@acme.example.com` | Interviewer |
| `support@acme.example.com` | Support / Compliance |

The same set exists for a second tenant at `@globex.example.com`.

| Local URL | What |
|---|---|
| <http://localhost:8080> | The app (through the Caddy edge proxy) |
| <http://localhost:8080/api/docs> | API reference (development only) |
| <http://localhost:8025> | Mailpit: every email the platform sends |
| <http://localhost:3000> | Grafana (with `--profile observability`) |
| <http://localhost:16686> | Jaeger traces (with `--profile observability`) |

Code changes reload automatically: the dev override mounts `api/` and `web/`
into the containers.

## Tests

```bash
make test          # or run the three commands below
docker compose -p cognivue-test -f docker-compose.yml -f docker-compose.test.yml run --rm --build api-test
docker compose -p cognivue-test -f docker-compose.yml -f docker-compose.test.yml run --rm --build web-test
make e2e           # browser tests against the production images
```

## Repository layout

| Path | Contents |
|---|---|
| `api/` | Python FastAPI service, migrations, audit verifier, CLI |
| `web/` | React + TypeScript front end |
| `e2e/` | Playwright browser tests |
| `docker/` | Caddy, Postgres init, Prometheus and Grafana config, dev-only secrets |
| `docker-compose*.yml` | Base, development, test and production definitions |
| `docs/` | Implementation plan, ADRs, decisions log, operations guides |

## Documentation

- [Docker and Compose guide](docs/operations/docker.md)
- [Deployment (staging / pilot)](docs/operations/deployment.md)
- [Architecture decision records](docs/adr/)
- [Open decisions from FSD Appendix B](docs/decisions.md)

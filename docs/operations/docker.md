# Docker and Docker Compose guide

Implements the containerization standard in §3 of the implementation plan.

## Compose files

| Command | Files used | Purpose |
|---|---|---|
| `docker compose up` | `docker-compose.yml` + `docker-compose.override.yml` (automatic) | Development: hot reload, Mailpit, seed data, debug ports on 127.0.0.1 |
| `docker compose -f docker-compose.yml -f docker-compose.test.yml ...` | base + test | API/web test runners, end-to-end stack (`--profile e2e`) |
| `docker compose -f docker-compose.yml -f docker-compose.prod.yml ...` | base + prod | Staging and pilot: registry images, TLS, resource limits |

Use a separate project name (`-p cognivue-test`) for test runs so they never touch
your development data.

## Services

| Service | Image | Networks | Notes |
|---|---|---|---|
| `proxy` | `caddy` | edge | Only public entry point; routes `/api/*` to `api`, the rest to `web` |
| `web` | built from `web/` | edge | nginx (unprivileged) in prod; Vite dev server in development |
| `api` | built from `api/` | edge, backend, observability | FastAPI; connects to Postgres as the restricted `cognivue_app` role |
| `migrate` | api image | backend | One-off: `alembic upgrade head` as the schema owner |
| `storage-init` | api image | backend | One-off: creates the private artifact bucket |
| `audit` | api image | backend, observability | Re-verifies every audit hash chain; exposes metrics on 9101 |
| `postgres` | `postgres:16-alpine` | backend | Roles created by `docker/postgres/init` |
| `redis` | `redis:7.4-alpine` | backend | Sessions and rate limits; password protected |
| `object-storage` | `chrislusf/seaweedfs` | backend | S3-compatible; swap for managed S3 via `S3_ENDPOINT_URL` |
| `mailer` | `axllent/mailpit` | backend | Development and e2e only |
| `seed` | api dev image | backend | Development only: demo tenants and users |
| `prometheus`, `grafana`, `jaeger` | official images | observability | `--profile observability` |

The `backend` and `observability` networks are `internal`: those containers have no
route to the internet. A container that publishes a debug port in development
also joins `edge`, because Docker cannot publish ports from internal-only networks.

## Secrets

Services read secrets from files mounted at `/run/secrets/<name>` (`*_FILE`
settings). `docker/dev-secrets/` holds obviously fake values so a fresh clone
works; the API and audit verifier refuse to start in staging/production if any
secret contains `dev-only`. Each service receives only the secrets it needs.

| Secret | Used by |
|---|---|
| `db_owner_password` | postgres, migrate |
| `db_app_password` | api, seed |
| `db_auditor_password` | audit |
| `redis_password` | redis, api |
| `s3_secret_key` | object-storage, storage-init, api |
| `mfa_encryption_key` | api (encrypts TOTP secrets at rest) |
| `smtp_password` | api (production only) |

## Image builds

- Multi-stage Dockerfiles with `dev`, `test` and `prod` targets; prod images run
  as non-root with read-only root filesystems.
- Behind a TLS-intercepting proxy, set `BUILD_CA_BUNDLE` to a PEM bundle; it is
  mounted as a BuildKit secret during package installation only.
- If package downloads hang inside builds on your network, set `BUILD_NETWORK=host`.

## Common tasks

```bash
docker compose logs -f api                       # follow API logs (JSON)
docker compose exec postgres psql -U cognivue_owner cognivue
docker compose run --rm seed                     # re-seed demo data
docker compose down -v                           # wipe all local data
OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318 docker compose --profile observability up -d
```

# Development-only secrets

These files let `docker compose up` work straight from a fresh clone. They are
**not secret** and must never be used outside local development and CI.

- The API refuses to start with `ENVIRONMENT=staging` or `production` if any
  secret contains `dev-only`.
- Staging and production set `SECRETS_DIR` to a directory populated from the
  secrets vault at deploy time (see `docs/operations/deployment.md`).

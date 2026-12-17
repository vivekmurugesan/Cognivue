# Deployment (staging and pilot)

Staging and the pilot run the platform with Docker Compose on a hardened Linux VM,
using the images CI built, scanned and pushed. Nothing is built on the server.

## One-time host setup

1. Install Docker Engine and the Compose plugin; apply the CIS Docker benchmark
   (rootless or userns-remap, log rotation, no TCP socket).
2. Open ports 80 and 443 only. Point the DNS name at the host.
3. Create `/etc/cognivue/secrets/` (mode 700, owned by root) and populate it from
   the secrets vault with **random** values for: `db_owner_password`,
   `db_app_password`, `db_auditor_password`, `redis_password`, `s3_secret_key`,
   `mfa_encryption_key`, `smtp_password`, `grafana_admin_password`.
4. Copy the repository's compose files and `docker/` directory to `/opt/cognivue`.
5. Create `/opt/cognivue/.env`:

   ```
   REGISTRY=ghcr.io/<owner>/cognivue
   TAG=<git commit SHA from CI>
   SECRETS_DIR=/etc/cognivue/secrets
   SITE_ADDRESS=cognivue.example.com
   PUBLIC_BASE_URL=https://cognivue.example.com
   SMTP_HOST=smtp.provider.example
   SMTP_USERNAME=...
   MAIL_FROM=Cognivue <no-reply@example.com>
   ```

Caddy obtains and renews the TLS certificate for `SITE_ADDRESS` automatically.

## Deploy or roll back

```bash
cd /opt/cognivue
docker compose -f docker-compose.yml -f docker-compose.prod.yml pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-build
```

To roll back, set `TAG` to the previous SHA and run the same two commands.
Migrations are forward-only; review a release's migrations before rolling back
across one.

## Bootstrap the first Super Admin

```bash
# password file from the vault, deleted afterwards
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm --no-deps \
  -v /root/bootstrap-password:/run/secrets/bootstrap:ro \
  api python -m app.cli create-super-admin --email ops@example.com --password-file /run/secrets/bootstrap
```

MFA enrolment is enforced at first sign-in.

## Backups

| Volume | Method |
|---|---|
| `postgres-data` | `docker compose exec postgres pg_dump -U cognivue_owner -Fc cognivue` nightly to encrypted off-host storage; test restores monthly |
| `object-data` | S3 sync of the bucket, or use a managed S3 service instead of the container |
| `redis-data` | Not backed up: sessions and counters only |

## Health and monitoring

- `https://<host>/api/health/ready` reports database, Redis and storage status.
- Run with `--profile observability` (or point Prometheus elsewhere) to collect
  metrics; `docker/prometheus/alerts.yml` includes the audit-chain alert.

#!/bin/sh
# Runs once, when the Postgres data volume is first initialised.
# Creates the restricted roles used by the services. Tables are owned by
# POSTGRES_USER (cognivue_owner) and created by the migrate service.
set -eu

app_password=$(cat /run/secrets/db_app_password)
auditor_password=$(cat /run/secrets/db_auditor_password)

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v dbname="$POSTGRES_DB" -v app_password="$app_password" -v auditor_password="$auditor_password" <<'SQL'
-- The application role: no superuser, no BYPASSRLS, does not own any table.
CREATE ROLE cognivue_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'app_password';
-- The audit verifier: may only execute the verification functions.
CREATE ROLE cognivue_auditor LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'auditor_password';
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"dbname" TO cognivue_app, cognivue_auditor;
SQL

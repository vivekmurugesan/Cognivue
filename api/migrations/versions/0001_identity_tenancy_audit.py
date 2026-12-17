"""Identity, tenancy, RBAC and audit (Phase 1).

Revision ID: 0001
Revises:
Create Date: 2026-12-16
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TENANT_TABLES = ("users", "user_invitations", "password_reset_tokens")

UPGRADE_SQL = r"""
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS citext;

-- Tenant context helpers. Values are set per transaction by the API.
CREATE FUNCTION app_current_tenant() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('app.tenant_id', true), '')::uuid
$$;

CREATE FUNCTION app_is_platform() RETURNS boolean
LANGUAGE sql STABLE AS $$
  SELECT coalesce(current_setting('app.is_platform', true), 'off') = 'on'
$$;

CREATE TABLE tenants (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name varchar(200) NOT NULL,
  slug varchar(63) NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]([a-z0-9-]*[a-z0-9])?$'),
  segment varchar(32) NOT NULL DEFAULT 'corporate' CHECK (segment IN ('agency', 'corporate')),
  status varchar(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended')),
  plan_code varchar(64),
  settings jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid REFERENCES tenants(id),
  email citext NOT NULL UNIQUE,
  full_name varchar(200),
  roles varchar(32)[] NOT NULL DEFAULT '{}',
  status varchar(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deactivated')),
  password_hash text,
  mfa_secret text,
  mfa_enabled boolean NOT NULL DEFAULT false,
  last_login_at timestamptz,
  password_changed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  -- Platform users have no tenant and are the only Super Admins.
  CONSTRAINT users_platform_role CHECK (
    (tenant_id IS NULL AND roles = ARRAY['super_admin']::varchar[])
    OR (tenant_id IS NOT NULL AND NOT ('super_admin' = ANY (roles)))
  ),
  CONSTRAINT users_roles_known CHECK (
    roles <@ ARRAY['super_admin','org_admin','recruiter','assessment_author',
                   'interviewer','support']::varchar[]
  )
);
CREATE INDEX users_tenant_idx ON users (tenant_id);

CREATE TABLE user_invitations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid REFERENCES tenants(id),
  email citext NOT NULL,
  roles varchar(32)[] NOT NULL,
  token_hash varchar(64) NOT NULL UNIQUE,
  invited_by uuid REFERENCES users(id),
  status varchar(16) NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'accepted', 'revoked')),
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX user_invitations_tenant_idx ON user_invitations (tenant_id, status);

CREATE TABLE password_reset_tokens (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id uuid REFERENCES tenants(id),
  user_id uuid NOT NULL REFERENCES users(id),
  token_hash varchar(64) NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Row-level security
-- ---------------------------------------------------------------------------
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenants_select ON tenants FOR SELECT
  USING (id = app_current_tenant() OR app_is_platform());
CREATE POLICY tenants_insert ON tenants FOR INSERT WITH CHECK (app_is_platform());
CREATE POLICY tenants_update ON tenants FOR UPDATE
  USING (id = app_current_tenant() OR app_is_platform())
  WITH CHECK (id = app_current_tenant() OR app_is_platform());
"""

TENANT_POLICY_SQL = """
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
CREATE POLICY {t}_isolation ON {t}
  USING (tenant_id = app_current_tenant() OR (tenant_id IS NULL AND app_is_platform()))
  WITH CHECK (tenant_id = app_current_tenant() OR (tenant_id IS NULL AND app_is_platform()));
"""

AUDIT_SQL = r"""
-- ---------------------------------------------------------------------------
-- Append-only, hash-chained audit log.
-- One chain per tenant plus a 'platform' chain. Rows are written only through
-- audit_append() and can never be updated or deleted.
-- ---------------------------------------------------------------------------
CREATE TABLE audit_events (
  id bigserial PRIMARY KEY,
  chain_id varchar(64) NOT NULL,
  seq bigint NOT NULL,
  tenant_id uuid,
  occurred_at timestamptz NOT NULL,
  actor_type varchar(16) NOT NULL,
  actor_id uuid,
  action varchar(64) NOT NULL,
  target_type varchar(64),
  target_id varchar(64),
  outcome varchar(16) NOT NULL,
  ip inet,
  user_agent text,
  request_id varchar(64),
  details jsonb NOT NULL DEFAULT '{}'::jsonb,
  prev_hash varchar(64) NOT NULL,
  hash varchar(64) NOT NULL,
  UNIQUE (chain_id, seq)
);
CREATE INDEX audit_events_tenant_time_idx ON audit_events (tenant_id, occurred_at DESC);

CREATE FUNCTION audit_compute_hash(
  p_prev_hash text, p_chain_id text, p_seq bigint, p_occurred_at timestamptz,
  p_actor_type text, p_actor_id uuid, p_action text, p_target_type text, p_target_id text,
  p_outcome text, p_ip inet, p_user_agent text, p_request_id text, p_details jsonb
) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT encode(digest(jsonb_build_array(
    p_prev_hash, p_chain_id, p_seq,
    to_char(p_occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    p_actor_type, p_actor_id, p_action, p_target_type, p_target_id, p_outcome,
    host(p_ip), p_user_agent, p_request_id, p_details
  )::text, 'sha256'), 'hex')
$$;

CREATE FUNCTION audit_append(
  p_tenant_id uuid, p_actor_type text, p_actor_id uuid, p_action text,
  p_target_type text, p_target_id text, p_outcome text, p_ip inet,
  p_user_agent text, p_request_id text, p_details jsonb
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  v_chain text := coalesce(p_tenant_id::text, 'platform');
  v_prev text;
  v_seq bigint;
  v_now timestamptz := clock_timestamp();
  v_id bigint;
BEGIN
  -- A caller may write only to its own tenant's chain or to the platform chain.
  IF p_tenant_id IS NOT NULL AND p_tenant_id IS DISTINCT FROM app_current_tenant() THEN
    RAISE EXCEPTION 'audit_append: tenant mismatch' USING ERRCODE = '42501';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('audit:' || v_chain, 0));
  SELECT hash, seq INTO v_prev, v_seq FROM audit_events
    WHERE chain_id = v_chain ORDER BY seq DESC LIMIT 1;
  v_prev := coalesce(v_prev, repeat('0', 64));
  v_seq := coalesce(v_seq, 0) + 1;
  INSERT INTO audit_events (chain_id, seq, tenant_id, occurred_at, actor_type, actor_id,
    action, target_type, target_id, outcome, ip, user_agent, request_id, details,
    prev_hash, hash)
  VALUES (v_chain, v_seq, p_tenant_id, v_now, p_actor_type, p_actor_id, p_action,
    p_target_type, p_target_id, p_outcome, p_ip, p_user_agent, p_request_id,
    coalesce(p_details, '{}'::jsonb), v_prev,
    audit_compute_hash(v_prev, v_chain, v_seq, v_now, p_actor_type, p_actor_id, p_action,
      p_target_type, p_target_id, p_outcome, p_ip, p_user_agent, p_request_id,
      coalesce(p_details, '{}'::jsonb)))
  RETURNING id INTO v_id;
  RETURN v_id;
END $$;

CREATE FUNCTION audit_block_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_events is append-only' USING ERRCODE = '42501';
END $$;
CREATE TRIGGER audit_events_no_update BEFORE UPDATE OR DELETE ON audit_events
  FOR EACH ROW EXECUTE FUNCTION audit_block_mutation();
CREATE TRIGGER audit_events_no_truncate BEFORE TRUNCATE ON audit_events
  FOR EACH STATEMENT EXECUTE FUNCTION audit_block_mutation();

ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY audit_events_select ON audit_events FOR SELECT
  USING (tenant_id = app_current_tenant() OR (tenant_id IS NULL AND app_is_platform()));

-- Verify one chain: recompute every hash and check the links.
CREATE FUNCTION audit_verify_chain(p_chain text)
RETURNS TABLE (chain_id text, valid boolean, checked bigint, first_bad_seq bigint)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  r audit_events%ROWTYPE;
  v_prev text := repeat('0', 64);
  v_expected_seq bigint := 1;
  v_checked bigint := 0;
BEGIN
  FOR r IN SELECT * FROM audit_events a WHERE a.chain_id = p_chain ORDER BY a.seq LOOP
    IF r.seq <> v_expected_seq OR r.prev_hash <> v_prev OR r.hash <> audit_compute_hash(
         r.prev_hash, r.chain_id, r.seq, r.occurred_at, r.actor_type, r.actor_id, r.action,
         r.target_type, r.target_id, r.outcome, r.ip, r.user_agent, r.request_id, r.details) THEN
      RETURN QUERY SELECT p_chain, false, v_checked, r.seq;
      RETURN;
    END IF;
    v_prev := r.hash;
    v_expected_seq := v_expected_seq + 1;
    v_checked := v_checked + 1;
  END LOOP;
  RETURN QUERY SELECT p_chain, true, v_checked, NULL::bigint;
END $$;

CREATE FUNCTION audit_chains() RETURNS SETOF text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT DISTINCT chain_id::text FROM audit_events
$$;

-- ---------------------------------------------------------------------------
-- Narrow lookups for flows that run before the tenant is known. Each returns
-- only identifiers; the API then sets the tenant context and reads under RLS.
-- ---------------------------------------------------------------------------
CREATE FUNCTION auth_user_by_email(p_email text)
RETURNS TABLE (user_id uuid, tenant_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT id, tenant_id FROM users WHERE email = p_email::citext
$$;

CREATE FUNCTION auth_user_by_id(p_user_id uuid)
RETURNS TABLE (user_id uuid, tenant_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT id, tenant_id FROM users WHERE id = p_user_id
$$;

CREATE FUNCTION auth_invitation_by_token(p_token_hash text)
RETURNS TABLE (invitation_id uuid, tenant_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT id, tenant_id FROM user_invitations WHERE token_hash = p_token_hash
$$;

CREATE FUNCTION auth_reset_by_token(p_token_hash text)
RETURNS TABLE (reset_id uuid, tenant_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT id, tenant_id FROM password_reset_tokens WHERE token_hash = p_token_hash
$$;

CREATE FUNCTION auth_email_in_use(p_email text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM users WHERE email = p_email::citext)
      OR EXISTS (SELECT 1 FROM user_invitations
                 WHERE email = p_email::citext AND status = 'pending' AND expires_at > now())
$$;

-- Operational counts for the Super Admin dashboard: no personal data.
CREATE FUNCTION platform_tenant_stats()
RETURNS TABLE (tenant_id uuid, active_users bigint, pending_invitations bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
  SELECT t.id,
    (SELECT count(*) FROM users u WHERE u.tenant_id = t.id AND u.status = 'active'),
    (SELECT count(*) FROM user_invitations i
      WHERE i.tenant_id = t.id AND i.status = 'pending' AND i.expires_at > now())
  FROM tenants t
  WHERE app_is_platform()
$$;

-- ---------------------------------------------------------------------------
-- Privileges. PostgreSQL lets PUBLIC execute new functions by default, so the
-- privileged functions are revoked from PUBLIC and granted to named roles only.
-- ---------------------------------------------------------------------------
REVOKE ALL ON FUNCTION audit_append(uuid, text, uuid, text, text, text, text, inet, text,
  text, jsonb), audit_verify_chain(text), audit_chains(), auth_user_by_email(text),
  auth_user_by_id(uuid), auth_invitation_by_token(text), auth_reset_by_token(text),
  auth_email_in_use(text), platform_tenant_stats() FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO cognivue_app, cognivue_auditor;
GRANT SELECT, INSERT, UPDATE ON tenants, users, user_invitations, password_reset_tokens
  TO cognivue_app;
GRANT SELECT ON audit_events TO cognivue_app;
GRANT EXECUTE ON FUNCTION app_current_tenant(), app_is_platform(), audit_append(
  uuid, text, uuid, text, text, text, text, inet, text, text, jsonb),
  auth_user_by_email(text), auth_user_by_id(uuid), auth_invitation_by_token(text),
  auth_reset_by_token(text), auth_email_in_use(text), platform_tenant_stats()
  TO cognivue_app;
GRANT EXECUTE ON FUNCTION audit_verify_chain(text), audit_chains() TO cognivue_auditor;
"""


def upgrade() -> None:
    op.execute(UPGRADE_SQL)
    for table in TENANT_TABLES:
        op.execute(TENANT_POLICY_SQL.format(t=table))
    op.execute(AUDIT_SQL)


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS audit_events CASCADE;
        DROP TABLE IF EXISTS password_reset_tokens, user_invitations, users, tenants CASCADE;
        DROP FUNCTION IF EXISTS audit_block_mutation, audit_append, audit_compute_hash,
          audit_verify_chain, audit_chains, auth_user_by_email, auth_user_by_id,
          auth_invitation_by_token, auth_reset_by_token, auth_email_in_use,
          platform_tenant_stats, app_current_tenant, app_is_platform CASCADE;
        """
    )

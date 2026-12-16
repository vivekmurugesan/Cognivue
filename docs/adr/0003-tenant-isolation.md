# ADR 0003: Tenant isolation with PostgreSQL row-level security

**Status:** Proposed

## Context

FR-001 requires that one customer can never see another's data. Application-level
`WHERE tenant_id = ...` filters are easy to forget in one query.

## Decision

Shared schema, `tenant_id` on every tenant-owned table, enforced twice:

1. **Database:** RLS policies compare `tenant_id` with the transaction-local
   setting `app.tenant_id`. The API connects as `cognivue_app`, which owns no
   tables, is not a superuser and has `NOBYPASSRLS`. Without a tenant context,
   queries return no rows.
2. **Application:** routes also check the tenant explicitly and return 404 for
   other tenants' IDs.

The context is applied at the start of every transaction (SQLAlchemy
`after_begin`), so a mid-request commit cannot drop it.

Flows that run before the tenant is known (login, invitation and reset links)
use narrow `SECURITY DEFINER` functions that return only identifiers; the API
then sets the tenant context and reads under RLS.

Platform Super Admins run in a "platform" context that can see the `tenants`
table and aggregate counts (`platform_tenant_stats()`), but no tenant users,
invitations or audit rows.

## Consequences

- Isolation tests run directly against the database as well as through the API.
- New tenant-owned tables must add the standard policy in their migration;
  `test_rls_without_context_returns_nothing` should be extended with each one.

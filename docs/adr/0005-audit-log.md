# ADR 0005: Audit log design

**Status:** Proposed

## Decision

- One `audit_events` table with a hash chain per tenant plus a `platform` chain.
  Each row stores the previous row's hash and its own SHA-256 over a canonical
  JSON array of its fields.
- Rows are inserted only through the `audit_append()` function, which takes a
  per-chain advisory lock, computes the hash and refuses to write to another
  tenant's chain. The application role has `SELECT` only.
- Triggers block `UPDATE`, `DELETE` and `TRUNCATE` for every role, including the owner.
- The `audit` container connects as `cognivue_auditor`, which can only execute
  `audit_verify_chain()` and `audit_chains()`. It re-verifies every chain on an
  interval and exports `cognivue_audit_all_chains_valid`; Prometheus alerts on 0.

## Limits

This is tamper-*evident*, not tamper-proof: a database superuser can disable the
triggers and rewrite a whole chain. Before production, anchor chain heads
externally (for example, periodically write the latest hash of each chain to
write-once object storage). Retention-driven deletion will need a documented,
audited archival procedure rather than row deletes.

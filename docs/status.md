# Delivery status

## Phase 0 — Discovery, architecture & foundations

| Exit criterion (implementation plan) | Status |
|---|---|
| Appendix B decisions logged or defaults accepted | Defaults logged in [decisions.md](decisions.md); **awaiting stakeholder confirmation** |
| ADRs approved | Drafted in [adr/](adr/); **awaiting approval** |
| Fresh clone starts with one `docker compose up` (Docker only) | Done |
| CI green, every job in containers | Workflow in `.github/workflows/ci.yml`; runs on the first push/PR to GitHub |
| Skeleton deployed to staging from registry images | Production compose file and runbook ready; **needs a staging host and registry access** |
| Wireframes signed off by the design partner | **Not started** (design work, outside this repository) |
| Observability baseline (logs, metrics, traces, alerts) | Done (`--profile observability`) |
| Policy test corpus seeded | Deferred to Phase 4 start, when the AI provider is chosen |

## Phase 1 — Identity, tenancy, RBAC & audit

| Requirement | Status | Evidence |
|---|---|---|
| FR-001 multi-tenant isolation | Done | Postgres RLS + app checks; `api/tests/test_tenant_isolation.py` |
| FR-002 role-based access | Done | Permission matrix in `api/app/rbac.py`; every route tested per role in `test_rbac_matrix.py` |
| FR-003 invitation-based activation | Done (organization users) | Single-use, 72 h tokens; `test_invitations.py`. Candidate OTP is Phase 3 |
| FR-004 password reset / recovery | Done | `test_password_reset.py` |
| FR-005 session expiry | Done (framework) | 30 min idle / 12 h absolute; candidate sessions use it in Phase 3 |
| MFA for privileged admins (§14.1) | Done | TOTP required for Super Admin, optional for others, replay-protected |
| §11.1 audit trail | Done | Append-only, hash-chained per tenant; verified by the `audit` container |
| §6.1 organization onboarding | Done, except self-service registration and plan selection (Phase 6) |
| Super Admin without access to tenant content (FR-043) | Done | `test_platform.py` |

### Test totals

- API: 87 tests (unit and integration against real Postgres and Redis), lint and format checks
- Web: typecheck, lint, 8 unit tests
- End-to-end: 6 browser journeys against the production images

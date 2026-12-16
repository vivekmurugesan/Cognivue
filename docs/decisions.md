# Open decisions (FSD Appendix B)

Defaults were adopted so Phase 0–1 could proceed. Each needs confirmation by the
named date in the implementation plan; changing a default later is noted under
"Impact if changed".

| # | Decision | Default adopted | Needed by | Impact if changed |
|---|---|---|---|---|
| 1 | First design-partner segment | Both: tenants have a `segment` of `agency` or `corporate` | Phase 2 | None: the data model is identical |
| 2 | Three MVP job families and languages | Software developer (Python, JavaScript), QA automation (Python), data/platform (SQL, Python) | Phase 2 | Template content and sandbox runner images |
| 3 | Pause/resume policy | Continuous timer with reconnect grace period | Phase 3 | Session and timer logic |
| 4 | First AI provider and models | Provider per FSD §12; tenants already store permitted providers | Phase 4 | Gateway adapter selection only |
| 5 | Sandbox architecture | Per-run Docker container with gVisor, no network | Phase 3 | Sandbox runner implementation |
| 6 | Credit deduction event | Assessment start, reversible | Phase 6 | Billing ledger rules |
| 7 | Retention period and deletion | Per-tenant setting, default 365 days (30–3650), stored now, enforced from Phase 3 | Phase 7 | Retention job configuration |
| 8 | Candidate-visible report fields | Status only | Phase 5 | Report API field filtering |
| 9 | Human-review agreement threshold | Measured during the pilot | Pilot start | None before the pilot |

## Decisions made during Phase 0–1

| Decision | Reason |
|---|---|
| Emails are globally unique across tenants | One sign-in page without asking for an organization first |
| MFA required for Super Admins, optional for others | FSD §14.1 "privileged administrators where feasible"; configurable via `MFA_REQUIRED_ROLES` |
| Tenant creation by Super Admin only | Self-service registration (§6.1) deferred until plan selection exists (Phase 6) |
| Users may hold several roles | Small organizations combine Recruiter and Interviewer |

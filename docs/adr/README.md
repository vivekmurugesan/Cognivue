# Architecture decision records

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-technology-stack.md) | Python/FastAPI API, React/TypeScript web, PostgreSQL, Redis | Proposed |
| [0002](0002-containerization.md) | Docker and Docker Compose for every environment | Accepted (stakeholder requirement) |
| [0003](0003-tenant-isolation.md) | Tenant isolation with PostgreSQL row-level security | Proposed |
| [0004](0004-sessions-and-authentication.md) | Server-side sessions, CSRF, TOTP MFA | Proposed |
| [0005](0005-audit-log.md) | In-transaction, hash-chained, append-only audit log | Proposed |
| [0006](0006-object-storage.md) | SeaweedFS as the local S3-compatible store | Proposed |

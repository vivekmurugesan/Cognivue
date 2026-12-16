# ADR 0002: Docker and Docker Compose everywhere

**Status:** Accepted (stakeholder requirement, implementation plan §3)

## Decision

Every service, dependency, build, test run and deployment runs in Docker
containers orchestrated by Docker Compose. See [docs/operations/docker.md](../operations/docker.md).

## Notes on implementation choices

- The audit log is written **inside the API's database transaction** rather than
  by a separate `audit` writer service, so an action and its audit record commit
  or roll back together. The `audit` container instead continuously verifies the
  hash chains and raises an alert on tampering (see ADR 0005).
- Images are built once in CI, tagged with the commit SHA, scanned with Trivy,
  pushed to GHCR, and pulled unchanged by staging and the pilot.

# ADR 0004: Sessions, CSRF and MFA for organization users

**Status:** Proposed

## Decision

- **Server-side sessions in Redis.** The browser holds a random token in an
  `HttpOnly`, `SameSite=Lax` cookie (`Secure` in production). Redis stores the
  token's hash. Idle timeout 30 minutes (sliding), absolute lifetime 12 hours.
  Deactivation, password change and reset revoke all of a user's sessions;
  suspension of a tenant takes effect on the next request because status is
  re-checked every time.
- **CSRF:** double-submit token. A readable `cv_csrf` cookie must be echoed in the
  `X-CSRF-Token` header on every unsafe request.
- **Passwords:** Argon2id; minimum 12 characters. Login failures are generic and
  rate-limited per email (5 per 15 minutes) and per IP.
- **MFA:** TOTP. Required for roles in `MFA_REQUIRED_ROLES` (default
  `super_admin`), optional for others. Secrets are encrypted at rest with a key
  from a Docker secret; each code is accepted once (replay protection).
- **Invitations and resets:** random single-use tokens, stored as SHA-256 hashes,
  72-hour and 30-minute lifetimes.

## Not yet decided

- Enterprise SSO (SAML/OIDC) is Release 1.2.
- Candidate one-time-passcode access is Phase 3 and will reuse the session framework.

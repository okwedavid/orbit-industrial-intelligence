# Security

This document states what ORBIT protects, how, and what it does **not** cover.

## Threat model

| Threat | Mitigation | Verified by |
|---|---|---|
| Cross-organisation data access | Every query scoped by `organisation_id` from the authenticated principal; the org header may select, never introduce | `test_privacy_no_cross_org_read`, `test_org_header_must_match_membership` |
| Privilege escalation via UI bypass | Capabilities checked on the backend for every mutating route | `test_rbac.py` role × action matrix |
| Stolen refresh token replay | Single-use rotating tokens, server-side SHA-256 hashes, family revocation on reuse | `test_refresh_rotation_and_reuse_detection`, `test_forged_refresh_token_rejected` |
| Credential stuffing | argon2id hashing, uniform login error, per-client rate limiting | manual + smoke |
| Secret leakage | `.env` gitignored, production refuses default `JWT_SECRET`, no secrets in the browser bundle | config guard + review |
| Malicious upload | content-type + magic-byte validation, decode-or-reject, size limits, checksummed storage | `vision_service.validate_image_bytes` |
| Log-based secret exposure | structlog JSON redaction of tokens/passwords | `core/logging.py` |
| Unaudited privileged actions | `audit_logs` row on login, role change, inspection create/review, report generation, anomaly status, task transitions | smoke test + admin UI |

## Authentication

- **Passwords:** argon2id via `argon2-cffi`, parameters at the library defaults (memory-hard). Never logged, never returned.
- **Access tokens:** HS256 JWT, 12 h default (`access_token_minutes`), carrying `sub`, `org`, `role`, `orgs[]`, `exp`. Verified on every request.
- **Refresh tokens:** 48-byte URL-safe random, delivered as an **HttpOnly, SameSite=Lax** cookie scoped to `/api/v1/auth`. Only `sha256(token)` is stored in `refresh_tokens`.
  - **Rotation:** each refresh marks the presented token `used_at` and issues a new one.
  - **Replay detection:** a token with `used_at` set that is presented again revokes *every* live session for that user and clears the cookie. This is the single most important session property and is regression-tested.
  - **Expiry:** `refresh_token_days` (7 default); expired sessions are rejected and pruned by the scheduler.
- **Cookie security:** `COOKIE_SECURE=true` must be set behind HTTPS. `SameSite=Lax` blocks cross-site form posts from carrying the cookie.

## Authorisation

Six roles with explicit capability sets (`app/api/deps.py: CAPABILITIES`):

```
owner              { * }
admin              { * }
plant_manager      asset:write facility:write inspection:write inspection:review
                   task:write task:assign telemetry:write document:write report:read
                   twin:write org:read audit:read admin:read
maintenance_engineer  asset:write inspection:write inspection:review task:write
                   task:assign telemetry:write document:write twin:write org:read
quality_inspector  inspection:write inspection:review document:write asset:write org:read
analyst            org:read
```

Rules:

- `*` is reserved for Owner and Admin (member management, role changes, organisation settings).
- The frontend hides controls a role cannot use, **but every route re-checks**. Hiding is UX; the API is the control.
- Role changes are audit-logged with actor and target.

## Organisation isolation

`Principal.organisation_id` is resolved from the JWT **and validated against the user's membership** on every request. The `X-Organisation-Id` header can only switch to an organisation the user is a member of; anything else is a `403`. Every query places `organisation_id` in its `WHERE` clause — there is no "admin sees all" path except an explicit superadmin flag that the demo does not grant.

## Data handling

| Data | At rest | Notes |
|---|---|---|
| Passwords | argon2id hash | never reversible |
| Refresh tokens | SHA-256 hash | raw token exists only in the client cookie |
| API access tokens | not stored server-side | short-lived, stateless |
| Uploaded images | filesystem, checksummed | `STORAGE_ROOT`, outside the repo |
| Documents | DB + `vector(768)` chunks | org-scoped |
| Audit logs | DB, append-only by convention | actor, entity, IP, metadata |

- **Backups:** the deployment doc covers database dump and storage backup; nothing in the application prevents it.
- **Deletion:** organisation deletion cascades through foreign keys; storage cleanup is an operational step documented in deployment.

## Transport

- The browser talks HTTPS to the web app; the web app proxies `/api/*` to the API **server-side**. Internal service URLs and any API keys never reach the client.
- CORS is an explicit allowlist (`ALLOWED_ORIGINS`), not `*`.
- Security headers (`nosniff`, `DENY` framing, referrer policy, HSTS in production) are set by both the API and Next.js.

## Rate limiting

A per-client token bucket (`RATE_LIMIT_PER_MINUTE`, default 240) is applied by middleware. This protects against brute-force and runaway clients; it is **not** a DDoS defence — a reverse proxy or CDN belongs in front for that.

## What is NOT covered

Stated plainly so nobody assumes protection that does not exist:

- **No SSO / SAML / OIDC.** Local accounts only.
- **No MFA.** Passwords plus session resilience only.
- **No field-level encryption.** Database encryption at rest depends on the hosting layer.
- **No DDoS protection in the application.**
- **No formal penetration test.** The checks above are engineering tests, not an independent audit.
- **No SIEM integration.** Audit logs are queryable in the admin UI and the database, not streamed.
- **No automatic secret rotation.**
- **No data residency guarantees** beyond wherever the deployment's database runs.
- **No CSP nonce hardening** on the web app in this build (a static header policy is set).

## Reporting a vulnerability

Open a private security advisory on the repository rather than a public issue. Include the affected version, a reproduction, and the potential impact.

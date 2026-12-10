# ORBIT — deployment status

_Last verified: 2026-12-07_

## What is live

| Thing | State |
|---|---|
| Source repository | ✅ <https://github.com/okwedavid/orbit-industrial-intelligence> (public, Apache-2.0, `main`) |
| Working application | ✅ running and verified (see below) |
| Public hosted URL | ❌ not yet — one account-level blocker, quoted below |

The full application has been started and exercised end to end: every page
returns 200, every API endpoint returns 200, login through the Next.js proxy
succeeds, and an image uploaded through the proxy runs the real vision model
(`decision = pass`, 58.6 ms).

## The blocker, stated exactly

Both hosting attempts failed for the **same** reason — a payment method is
required on the account. This is not a permissions problem, not a code problem,
and not something a token scope can fix.

```
Render     POST /v1/services   -> 402  "Payment information is required to
                                       complete this request. To add a card,
                                       visit https://dashboard.render.com/billing"
           (identical for Docker and native runtimes, free plan)

Render     POST /v1/postgres   -> 400  "cannot have more than one active free
                                       tier database"   (slot held by terrapulse-db)

GitHub     Actions job start   -> "The job was not started because your account
                                    is locked due to a billing issue."
```

Free-plan services still cost $0 — a card on file is identity verification.

## How to close it

### Option 1 — add a card (10 minutes, uses what is already built)

1. <https://dashboard.render.com/billing> → add a payment method.
2. <https://dashboard.render.com/blueprint/new> → select
   `okwedavid/orbit-industrial-intelligence` → **Apply**.
   This creates `orbit-db` (Postgres 16 + pgvector), `orbit-api` and `orbit-web`
   from `infra/render.yaml`, and generates `JWT_SECRET` automatically.
3. In the `orbit-api` shell, run:
   ```bash
   cd /app/backend && python -m app.seed
   ```
4. Set `ALLOWED_ORIGINS` on `orbit-api` to the `orbit-web` URL, then check
   `/api/ready` and `/login`.

Note: the free Postgres slot is currently used by `terrapulse-db`. Delete or
upgrade that database first, or point `DATABASE_URL` at it instead.

### Option 2 — no card at all (Hugging Face Space)

`infra/space/` contains a **single container** that runs PostgreSQL 17 +
pgvector, the API and the web app together, on one public port. No external
database, no object storage, no payment method.

1. Create a Space at <https://huggingface.co/new-space> → SDK **Docker** →
   free CPU tier.
2. Push this repository to it:
   ```bash
   git remote add space https://huggingface.co/spaces/<user>/<space>
   git push space main
   ```
   the Space builds `Dockerfile` from the repository root; point it at
   `infra/space/Dockerfile` or copy that directory to the Space root.
3. The image seeds itself on first boot. Demo login:
   `demo@orbit.industrial` / `OrbitDemo!2026`.

The entrypoint (`infra/space/start.sh`) was executed against a genuinely empty
volume during development and passed: `initdb` → 4 Alembic migrations → API
healthy → web healthy → background seed, `/login` serving in ~9 s.

### Option 3 — your own machine

```bash
docker compose -f infra/docker-compose.yml up --build
```

## What was verified in this round

- Cold-boot migrations against an empty database: 4 revisions applied, 35
  tables, `vector` extension present.
- Seed on an empty database: 144 s, three demo users, telemetry, anomaly
  events, documents indexed, demo inspections run through the real model.
- 12 application pages: all 200.
- 13 API endpoints: all 200 (overview, assets, tasks, inspections, anomalies,
  documents, reports, twin layouts, admin organisation/members/audit/data
  sources, notifications).
- Vision inference through the Next.js proxy: `model_key msdd-cls-v1`,
  `decision pass`, `inference_ms 58.6`.
- Entrypoint run from cold: `/login` reachable in 9 s, API proxied correctly.

## Two bugs this round found and fixed

1. `postgresql.conf` got an unquoted `listen_addresses = 127.0.0.1`, which
   Postgres parses as a number and refuses to boot on. Now quoted.
2. The entrypoint hard-failed when `/data` was not writable. It now falls back
   to a temporary directory and logs a clear warning that data will not persist.

---

## Sandboxed-preview compatibility

The app also runs inside a sandboxed iframe (`sandbox="allow-scripts"`), which
is how hosted previews render it, and that environment exposed three real bugs
that a normal browser tab never shows. All three are fixed.

### 1. `localStorage` throws (fixed)

A document in a sandboxed frame without `allow-same-origin` has a null origin,
and reading `window.localStorage` raises a `SecurityError`:

```
Failed to read the 'localStorage' property from 'Window':
  The document is sandboxed and lacks the 'allow-same-origin' flag.
```

Sign-in returned 200 with a valid token, then threw while storing it, so the
session was never established and the user stayed on the page with no visible
error. All session reads/writes now go through a helper that probes storage
once and falls back to an in-memory map.

### 2. Form submission is blocked (fixed)

Without the `allow-forms` token the browser refuses the submit action and the
`onSubmit` handler never runs — clicking **Sign in** did visibly nothing:

```
Blocked form submission to '' because the form's frame is sandboxed
and the 'allow-forms' permission is not set.
```

The sign-in panel is now a `div` with a `type="button"` whose `onClick` runs the
same function; Enter-to-submit is wired per input.

### 3. Every request is cross-origin (fixed)

To an opaque origin every request is cross-origin, including Next.js's own
client-navigation `?_rsc=` fetches. Those failed CORS, Next fell back to full
page loads, and each reload destroyed the in-memory session — hence landing back
on sign-in. `src/middleware.ts` now echoes `access-control-allow-origin` for the
null origin, and the `/api` proxy does the same for the API hop.

### Verified

Driven with a real Chromium against an iframe sandboxed exactly like the
preview: sign in succeeds and lands on the dashboard.

![Dashboard rendered inside a sandboxed iframe](preview-dashboard.png)

Ordinary same-origin use is unchanged — no CORS headers are emitted for normal
requests, and the FastAPI allow-list is untouched.

---

## "Something went wrong / Not authenticated" (fixed)

Reported symptom: the dashboard **shell** appeared (sidebar, header, bell icon)
with an error card reading *Something went wrong — Not authenticated* and a
Retry button that never succeeded.

That combination is diagnostic. A shell means `AuthProvider` believed a session
existed; an immediate 401 means the API disagreed.

### Cause

The local `JWT_SECRET` was regenerated when the workspace was reset, so the
token in the browser had been signed with a key the server no longer used.
Every request carrying it was rejected:

```
GET /api/v1/overview  ->  401  {"detail":"Not authenticated"}
```

Three defects turned that into a dead end rather than a re-login:

1. **Stale token was never discarded.** `api.ts` cleared storage on 401 but not
   inside `/auth/`, and the arbitrary `Retry` button re-sent the same dead
   token forever.
2. **Pages fetched before auth resolved.** Rendering a layout does not prevent
   its children's effects from running, so pages fired their first API call
   with no `Authorization` header, collected a 401, and kept that error state.
3. **No explanation.** The user was returned to a sign-in page that looked
   untouched, with no hint that a session had existed and expired.

### Fix

- `Shell` does not render its children until a session exists.
- A 401 outside `/auth/` clears the session and redirects to
  `/login?reason=expired`.
- The sign-in page states plainly that the session ended.
- The dev API reads its secret from `.orbit-dev-secret` in the workspace
  (gitignored), so a restart no longer invalidates live sessions.

### Verified

| Scenario | Before | After |
|---|---|---|
| Valid sign-in → dashboard | error card | dashboard renders |
| Navigate to `/assets` | 401 error card | page loads, 0 auth errors |
| Reload holding a stale token | dead error card | `/login` with explanation |

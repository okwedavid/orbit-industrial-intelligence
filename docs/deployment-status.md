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

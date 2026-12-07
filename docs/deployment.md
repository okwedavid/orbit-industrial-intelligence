# Deployment

This document is explicit about what was **executed and verified** versus what was **authored but not run**, because the difference matters.

## Verification status at a glance

| Path | Status | Evidence |
|---|---|---|
| Native (Postgres + uvicorn + next) | ✅ **Executed end-to-end** | Migrations applied, 58,464 readings seeded, 40/40 smoke tests, all 12 pages served 200 |
| Background scheduler | ✅ **Executed** | `python -m app.workers.scheduler --once` → 3 jobs ok |
| Docker images | ⚠️ **Authored, not built** | Docker was unavailable in the build sandbox; CI builds both images |
| Docker Compose stack | ⚠️ **Authored, not run** | CI runs a boot + smoke job |
| Public cloud instance | ❌ **Not deployed** | No credentials; see "Blocker" below |

**No public deployment was performed.** Any claim otherwise would be false.

## 1. Native deployment (verified)

### Requirements

- Python 3.11+ (3.13 was used during development)
- Node 20+
- PostgreSQL 15+ **with the pgvector extension** (PostgreSQL 17 + pgvector 0.8.1 was used)
- ~2 GB RAM, ~2 GB disk for code + artifacts, ~150 MB for the seeded database

### Steps

```bash
git clone <repo> orbit && cd orbit
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste into JWT_SECRET

python -m venv .venv && source .venv/bin/activate
pip install -e "backend/[dev]"
cd frontend && npm install --no-audit --no-fund && cd ..

createdb orbit
psql orbit -c "CREATE EXTENSION IF NOT EXISTS vector;"

export DATABASE_URL="postgresql+psycopg://<user>@127.0.0.1:5432/orbit"
cd backend && alembic upgrade head && cd ..
python -m app.seed           # demonstration data
```

Run:

```bash
# terminal 1
cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000

# terminal 2
cd frontend && API_INTERNAL_URL=http://127.0.0.1:8000 npx next start -p 3000 -H 0.0.0.0

# terminal 3 (optional background jobs)
cd backend && python -m app.workers.scheduler
```

Verify:

```bash
curl -s localhost:8000/api/health   # {"status":"ok",...}
curl -s localhost:8000/api/ready    # {"status":"ready","checks":{"database":"ok","pgvector":"ok"}}
./scripts/smoke_test.sh             # 40 passed, 0 failed
```

### Environment

See `.env.example` for the full list. The only variables without which production will not boot correctly are `DATABASE_URL` and a strong `JWT_SECRET`; `ENVIRONMENT=production` enforces the secret check.

## 2. Docker Compose (authored, CI-verified)

```bash
export JWT_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
docker compose -f infra/docker-compose.yml up --build
docker compose -f infra/docker-compose.yml exec api python -m app.seed
```

Services: `db` (pgvector/pgvector:pg16), `redis` (reserved for future queuing), `api`, `worker` (same image, scheduler entrypoint), `web` (Next.js standalone).

**What to expect on first run:** the API container runs `alembic upgrade head` before starting uvicorn. If the database volume already contains an incompatible schema, the container will exit non-zero with a clear Alembic error rather than starting in a broken state.

**Not verified in the development environment** — Docker was not available. CI (`.github/workflows/ci.yml`) builds both images and runs the `compose-smoke` job which boots the stack, seeds it and runs `scripts/smoke_test.sh`. Treat a red CI run on those jobs as the authoritative signal.

## 3. Managed cloud (documented, not performed)

The intended production shape:

```
[ CDN / reverse proxy, TLS ]
        │
        ▼
[ web: Next.js standalone container ]──── server-side /api proxy ────▶ [ api container(s) ]
                                                                              │
                                     ┌────────────────────────────────────────┤
                                     ▼                                        ▼
                          [ managed Postgres 15+ WITH pgvector ]      [ object storage ]
                                     ▲
                          [ worker container: scheduler ]
```

Required managed affordances:

1. **Postgres with the `vector` extension available** — most managed Postgres offerings support it (Supabase, Neon, RDS with pgvector, Cloud SQL). Confirm the extension is installable/whitelisted before committing.
2. A reverse proxy terminating TLS and setting `COOKIE_SECURE=true`.
3. Persistent volume or object storage for `STORAGE_ROOT` (uploaded images, generated reports).
4. Secrets injected as environment variables, never baked into images.

### Blocker for this build

No cloud account or credentials were available in the development environment, and no public hostname was provisioned. The application itself has no cloud-specific requirement — the native run above demonstrates the full stack working against Postgres. To deploy: build the two images (`infra/Dockerfile.api`, `infra/Dockerfile.web`), provision Postgres with pgvector, set `DATABASE_URL`, `JWT_SECRET`, `ALLOWED_ORIGINS`, `COOKIE_SECURE=true`, `API_INTERNAL_URL`, run `alembic upgrade head`, then start `api`, `worker` and `web`.

## Operations

### Backups

```bash
pg_dump "$DATABASE_URL" | gzip > orbit-$(date -u +%Y%m%dT%H%MZ).sql.gz
tar czf orbit-storage-$(date -u +%Y%m%d).tgz -C "$STORAGE_ROOT" .
```

Test restores. A backup you have never restored is a hypothesis.

### Migrations

Migrations are additive by policy. Run `alembic upgrade head` before starting the new API version. To create one:

```bash
make revision m="describe the change"
```

Autogenerate does not understand pgvector: any migration touching `document_chunks.embedding` must be checked by hand (the initial migration was manually patched for exactly this reason).

### Scheduler

`python -m app.workers.scheduler` (or the `worker` Compose service). Jobs are lease-recorded in `job_runs`; run exactly one worker. Run it once for a manual sweep:

```bash
python -m app.workers.scheduler --once
```

### Health and readiness

- `GET /api/health` — liveness, no dependencies. Use for container restart decisions.
- `GET /api/ready` — checks Postgres and pgvector, returns 503 when either is unavailable. Use for load-balancer gating.

### Logs

Structured JSON via structlog to stdout. Ship with the platform's log driver. Tokens and passwords are redacted.

### Upgrades

```bash
git pull
pip install -e "backend/[dev]" && (cd frontend && npm ci && npm run build)
cd backend && alembic upgrade head
# restart api, worker, web
```

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `/api/ready` 503, `pgvector: missing` | extension not installed | `psql $DB -c "CREATE EXTENSION vector;"` |
| `NameError: Vector768` on `alembic upgrade` | autogenerated migration missing the manual vector patch | add `CREATE EXTENSION IF NOT EXISTS vector` + `import app.db.vector` |
| Login OK, all API calls 401 | missing `X-Organisation-Id` | the frontend wrapper adds it; API clients must too |
| Assistant always refuses | no documents indexed, or `ASSISTANT_MIN_SIMILARITY` too high | upload documents, lower the floor |
| Vision returns `unsupported` | model artifact missing from `ML_ARTIFACTS_DIR` | check the path; artifacts are bundled in the API image |
| Empty charts after seed | telemetry timestamps are historical | widen the time window on Predict |

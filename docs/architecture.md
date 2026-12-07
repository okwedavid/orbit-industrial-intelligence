# Architecture

## The shape

ORBIT is a **modular monolith**: one FastAPI application, one Next.js application, one scheduler process, one PostgreSQL database.

```
┌────────────────────────────────────────────────────────────────────┐
│  Browser                                                            │
│    └─ never talks to the API host directly; no keys, no internal URL│
└───────────────────────────────┬────────────────────────────────────┘
                                │ relative /api/* requests
┌───────────────────────────────▼────────────────────────────────────┐
│  Next.js 14 (App Router, standalone output)                        │
│    rewrites /api/:path*  →  ${API_INTERNAL_URL}/api/:path*         │
└───────────────────────────────┬────────────────────────────────────┘
                                │
┌───────────────────────────────▼────────────────────────────────────┐
│  FastAPI  /api/v1                                                  │
│    middleware: CORS → rate limit → security headers → request id   │
│    deps:       auth → principal → organisation scope → capability  │
│    routers:    auth assets vision telemetry twin intelligence      │
│                tasks reports admin router                          │
│    services:   crud telemetry vision simulator rag reports         │
│    ml:         anomaly embeddings vision_features                  │
└──────────┬────────────────────────────────────┬────────────────────┘
           │                                    │
┌──────────▼──────────┐              ┌──────────▼─────────────────┐
│  PostgreSQL 16      │              │  ML artifacts (joblib/json)│
│   + pgvector 0.8    │              │  bundled in the image      │
│   ~35 tables        │              └────────────────────────────┘
└──────────▲──────────┘
           │
┌──────────┴─────────────────────────────────────────────────────────┐
│  Scheduler (app.workers.scheduler)                                 │
│    anomaly_scan (15 min) · doc_reindex (6 h) · retention (24 h)    │
│    leases recorded in job_runs                                     │
└────────────────────────────────────────────────────────────────────┘
```

## Why a monolith

The customer is a plant with one IT generalist. A microservice topology would mean distributed tracing, service discovery, N message brokers and N backup procedures for a workload that fits comfortably on one machine. The monolith is not a shortcut; it is the correct architecture for this operational context.

The seams that would allow growth **already exist**:

| Seam | Today | If it needed to scale |
|---|---|---|
| Background work | `app.workers.scheduler`, DB-leased jobs | swap `run_once()` for a queue consumer; job bodies unchanged |
| Inference | in-process scikit-learn | the service boundary in `services/vision.py` / `ml/anomaly.py` is a plain function call that could become an HTTP call |
| Retrieval | SQL + pgvector | same interface, swap the embedder or vector store |
| Web | one Next.js app | already stateless; add replicas behind a load balancer |

## Request lifecycle

1. **CORS** — origin allowlist from `ALLOWED_ORIGINS`.
2. **Rate limit** — per-client token bucket, `RATE_LIMIT_PER_MINUTE`.
3. **Security headers** — `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, HSTS when HTTPS.
4. **Request id** — attached to logs and error responses, returned to the client.
5. **Authentication** — `Authorization: Bearer <jwt>` → `Principal(user, membership, organisation_id, role)`.
6. **Organisation scope** — `X-Organisation-Id` may *select* an org the user belongs to; it can never *introduce* one. Verified in `deps._resolve_principal`.
7. **Capability** — `require("capability")` on every mutating route.
8. **Audit** — security-relevant actions write an `audit_logs` row with actor, entity, IP and metadata.

## Data invariants

Enforced by the database, not by convention:

- `sensor_readings` append-only, `UNIQUE(sensor_id, ts)` — re-importing the same reading is a no-op, not a duplicate.
- `assets.status` constrained to five values.
- `maintenance_tasks.status` transitions validated against `ALLOWED_TRANSITIONS`.
- `inspections.decision` constrained to `pass | review | fail | unsupported`.
- `document_chunks.embedding` is `vector(768)` with an HNSW index.
- `model_registry(key, version)` unique — a model version is immutable.

## ML integration

### Vision

```
upload → validate_image_bytes (magic bytes, decode, size)
       → vision_service.predict (tile features → classifier → tiles → heatmap)
       → save_inspection (image checksummed, predictions, provenance)
```

Training and serving share `app/ml/vision_features.py` so the feature contract cannot drift. A `VisionError` from `load_model` produces an honest `unsupported` inspection row (image kept, no scores) rather than a fabricated answer or a dropped record.

### Anomaly

Training, evaluation and serving all go through one function, `fit_baseline_and_forest()`. This exists because a previous version fit the IsolationForest and the baseline separately in three places, and they drifted. The evaluation's fast path (`ml/evaluation/anomaly_fast.py`) is proven equal to the per-window serving path by `test_vectorised_path_matches_window_path`.

### Retrieval

Ingestion → chunk → embed (IDF hashing) → store `vector(768)`. Because IDF depends on the corpus, ingestion triggers a full re-embed of the organisation's chunks. Fine at demo scale; documented as the upgrade point for large libraries.

## Frontend architecture

- **App Router** with a `(app)` route group sharing the authenticated shell.
- **`lib/api.ts`** — the single fetch wrapper: attaches the bearer token and org header, redirects to `/login` on 401, exposes `apiBlobUrl`/`downloadFile` for PDF/CSV.
- **`lib/auth.tsx`** — `AuthProvider` / `useAuth()` holding `me` and the organisation list.
- **`lib/ui.tsx`** — presentation primitives (`PageHeader`, `Section`, `Kpi`, `Tabs`, `StatusBadge`, `Empty`, `ErrorBox`, `Toast`, `DemoBadge`). Every page composes these so styling cannot fork.
- **Server-side proxy** — the browser only ever calls relative `/api/*`; `next.config.mjs` rewrites to `API_INTERNAL_URL` on the server. No key or internal host reaches the client.

## What is deliberately not here

- No message queue (scheduler + DB leases are sufficient at this scale).
- No Redis dependency at runtime (it is available in Compose for future queuing; the API does not require it).
- No microservices, no service mesh, no Kubernetes manifests.
- No client-side state library — React state plus a fetch wrapper is enough for this surface area.

<div align="center">

# ORBIT

**Industrial Intelligence & Predictive Maintenance**

An AI-assisted maintenance platform for plants that need to see failure coming — and to know exactly how much to trust the signal when they do.

[Architecture](docs/architecture.md) · [Model cards](docs/model-cards/) · [Evaluation](docs/evaluation.md) · [Security](docs/security.md) · [Deployment](docs/deployment.md)

</div>

---

> **Advisory system.** ORBIT never controls machinery, PLCs, robots or safety systems. It surfaces evidence and recommendations; a qualified human decides and acts. Nothing here is a substitute for OEM service manuals or statutory inspection regimes.

> **Demonstration data.** The seeded organisation ships with clearly labelled `DEMO` data. Scores, images and documents in the demo org are synthetic or drawn from public research datasets — they are not a customer's records.

---

## Contents

1. [What ORBIT is](#1-what-orbit-is)
2. [Who it is for](#2-who-it-is-for)
3. [Feature overview](#3-feature-overview)
4. [Quick start](#4-quick-start)
5. [Demonstration data](#5-demonstration-data)
6. [Architecture](#6-architecture)
7. [Data model](#7-data-model)
8. [API](#8-api)
9. [Authentication & sessions](#9-authentication--sessions)
10. [Roles & permissions](#10-roles--permissions)
11. [The Vision module](#11-the-vision-module)
12. [The Predict module](#12-the-predict-module)
13. [The Twin module](#13-the-twin-module)
14. [The Intelligence module](#14-the-intelligence-module)
15. [Operations & maintenance workflow](#15-operations--maintenance-workflow)
16. [Reports](#16-reports)
17. [Design system](#17-design-system)
18. [Configuration](#18-configuration)
19. [Testing](#19-testing)
20. [Evaluation results](#20-evaluation-results)
21. [Datasets & licences](#21-datasets--licences)
22. [Security model](#22-security-model)
23. [Deployment](#23-deployment)
24. [Known limitations](#24-known-limitations)
25. [Roadmap](#25-roadmap)
26. [Licence & attribution](#26-licence--attribution)

---

## 1. What ORBIT is

ORBIT is a working industrial intelligence platform built around a single discipline: **do not claim what you cannot measure.**

It joins five things that are usually sold separately and badly — asset registry, computer-vision inspection, telemetry anomaly screening, a plant digital twin, and a document-grounded assistant — under one organisation-scoped, role-controlled application with a real audit trail.

Every number in the product traces to something: a database row, a model artifact with a recorded checksum, or an evaluation report in `ml/artifacts/`. Where a capability is not validated, the product says so in the interface rather than inventing a metric.

## 2. Who it is for

Primary market: **Nigerian and wider African manufacturing** — food and beverage, plastics, metal fabrication, bottling, cement, and the maintenance teams that keep them running. ORBIT is not hardcoded to any country; the organisation model carries country and industry without assuming Nigeria.

The people it serves:

| Role | What they need | What ORBIT gives them |
|---|---|---|
| Maintenance engineer | Know what to fix next | Anomaly events with contributing signals, task queue |
| Plant manager | Defend the maintenance budget | Facility reliability, open findings, overdue work |
| Quality inspector | Consistent visual acceptance | Audit-trail inspection with overlays and review |
| Reliability analyst | Evidence, not dashboards | Exportable records, evaluation reports, raw data |

## 3. Feature overview

| Module | State | Summary |
|---|---|---|
| **Overview** | Live | Real DB aggregates: asset counts, findings, anomalies, tasks, inspection trend, recent events, demo-mode banner |
| **Assets** | Live | Five-level hierarchy (Org → Facility → Line → Machine → Component), CRUD, CSV import/export, per-asset detail with telemetry, inspections, anomalies and tasks |
| **Vision** | Live | Upload → validate → preprocess → classify + localise → overlay (boxes / heatmap) → confidence + model provenance → human review → history → CSV/PDF |
| **Predict** | Live | Manual + CSV + batch telemetry ingestion with data-quality reports; calibrated anomaly screening with severity, contributors and limitations |
| **Twin** | Live | Three.js / React-Three-Fiber plant layout from database records; status colours, pulsing critical assets, click-through to asset detail |
| **Intelligence** | Live | RAG over org-scoped documents with pgvector; citations with page and section; explicit refusal when evidence is insufficient |
| **Operations** | Live | Maintenance tasks with a real state machine, assignment, comments, audit, notifications |
| **Reports** | Live | Six report kinds as PDF and CSV, generated from live records, each stating period, sources and limitations |
| **Administration** | Live | RBAC across six roles enforced backend-side, member management, model registry, data sources, audit log |
| **Predict · RUL** | **Not shipped** | No remaining-useful-life model is claimed. The C-MAPSS evaluation shows the data supports screening, not RUL estimation at this maturity. See §24 |

## 4. Quick start

### Prerequisites

- Python 3.11+ · Node 20+ · PostgreSQL 15+ **with the `vector` extension**
- ~2 GB free RAM for the API and web app; ML artifacts are pre-built in the repo

### Native (what was actually verified)

```bash
git clone https://github.com/okwedavid/orbit-industrial-intelligence.git
cd orbit-industrial-intelligence

cp .env.example .env            # then set JWT_SECRET
make setup                      # python venv + backend deps + npm install

# create the database (example assumes a local postgres superuser)
createdb orbit && psql orbit -c "CREATE EXTENSION IF NOT EXISTS vector;"

make migrate                    # alembic upgrade head
make seed                       # demonstration data (clearly labelled)
```

Run the two processes in separate terminals:

```bash
make api                        # http://127.0.0.1:8000  (docs at /api/docs)
make web                        # http://127.0.0.1:3000
```

Sign in with `demo@orbit.industrial` / `OrbitDemo!2026`.

### Docker Compose (authored, not executed in the dev sandbox)

```bash
JWT_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(48))") \
  docker compose -f infra/docker-compose.yml up --build
```

See [`docs/deployment.md`](docs/deployment.md) for the exact verification status of each path. The native path above is the one that was run end-to-end.

## 5. Demonstration data

`make seed` creates one organisation, **Meridian Precision Works (Demo)**, marked `is_demo = true` everywhere it touches data.

| | |
|---|---|
| Users | `demo@orbit.industrial` (plant manager), `engineer@…` (maintenance engineer), `qc@…` (quality inspector) |
| Password | `OrbitDemo!2026` |
| Plant | 1 facility, 2 production lines, 8 machines, components, sensors |
| Telemetry | 58,464 readings over 21 days at 15-minute cadence, **simulated** |
| Faults | 4 machines carry an injected degradation (bearing, imbalance, overheat, pressure drop); 4 are healthy |
| Inspections | 13 real inferences run through the trained vision model on MSDD test images |
| Documents | 4 fictional demo documents (pump manual, hydraulic-leak procedure, vision SOP, spindle notes) |
| Tasks / twin | 5 maintenance tasks, twin layout with 8 placed machines |

Every demo row carries `is_demo` and the API marks it. The UI shows a `DEMO` chip. **Demo data is never mixed with customer data** — the flag is set at creation, and reports state how many of the assets they cover are demonstration assets.

The telemetry generator is deterministic (`zlib.crc32(tag)` seeds each machine), so a reseed reproduces the same series.

## 6. Architecture

```
                       ┌──────────────────────────┐
   browser ───────────▶│  Next.js 14 (App Router) │
                       │  React 18 · TS · Tailwind│
                       └────────────┬─────────────┘
                                    │ /api/* rewrite (server-side)
                                    ▼
                       ┌──────────────────────────┐
                       │  FastAPI  · /api/v1      │
                       │  Pydantic · SQLAlchemy 2 │
                       └───┬───────────┬──────────┘
                           │           │
              ┌────────────▼──┐   ┌────▼───────────────┐
              │  PostgreSQL   │   │  ML layer (CPU)    │
              │  + pgvector   │   │  anomaly · vision  │
              └───────────────┘   │  embeddings (768)  │
                           ▲      └────────────────────┘
                           │
              ┌────────────┴──────────────┐
              │  Scheduler (app.workers)  │
              │  anomaly scan · reindex   │
              └───────────────────────────┘
```

**Modular monolith, by design.** One deployable API, one web app, one scheduler process. Modules communicate through the database and a shared service layer, not over the network. This is a deliberate choice for a platform whose operators are plant engineers, not SRE teams: fewer moving parts, simpler backups, one place to read the code. See [`docs/architecture.md`](docs/architecture.md) for the seams that would change if throughput demanded it.

## 7. Data model

33+ tables, all organisation-scoped through `organisation_id`, with Postgres RLS-style filtering done in the query layer (see §22).

```
organisations ─┬─ memberships ─── users
               ├─ facilities ─── production_lines ─── assets ─┬─ components
               │                                             ├─ sensors ─── sensor_readings
               │                                             ├─ inspections ─── inspection_predictions
               │                                             ├─ anomalies
               │                                             └─ maintenance_tasks ─── task_comments
               ├─ documents ─── document_chunks (vector(768))
               ├─ digital_twin_layouts ─── digital_twin_objects
               ├─ reports · notifications · audit_logs
               └─ model_registry ─── model_evaluations
refresh_tokens · job_runs          (platform tables, not org data)
```

Key invariants enforced in the schema:

- `sensor_readings` is append-only with `UNIQUE(sensor_id, ts)`.
- `assets.status ∈ {operational, idle, under_review, maintenance, decommissioned}`.
- `maintenance_tasks.status` transitions are validated against `ALLOWED_TRANSITIONS`.
- `inspections.decision ∈ {pass, review, fail, unsupported}`.
- `document_chunks.embedding` is `vector(768)` with an HNSW index.

## 8. API

Versioned under `/api/v1`, documented at `/api/docs` (OpenAPI 3.1 at `/api/openapi.json`).

| Group | Endpoints |
|---|---|
| Health | `GET /api/health`, `GET /api/ready` |
| Auth | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` |
| Registry | `/facilities`, `/production-lines`, `/asset-categories`, `/assets` (+ `/import`, `/export/csv`) |
| Vision | `POST /inspections` (multipart), `GET /inspections`, `GET /inspections/{id}`, `/image`, `/heatmap`, `/review`, `/export.csv`, `/models`, `/inspection-profiles` |
| Predict | `/sensors`, `/telemetry/series`, `/telemetry/latest`, `/telemetry/batches`, `POST /telemetry/import/csv`, `POST /telemetry/anomalies/scan`, `/anomalies` |
| Twin | `/twin/layouts`, `/twin/layouts/{id}` |
| Intelligence | `POST /assistant/ask`, `POST /assistant/feedback`, `/documents`, `/documents/{id}` |
| Operations | `/tasks`, `/tasks/{id}`, `PATCH /tasks/{id}?status=`, comments, `/notifications` |
| Reports | `GET /reports/kinds`, `POST /reports`, `GET /reports`, `GET /reports/{id}/download` |
| Admin | `/admin/organisation`, `/admin/members`, `/admin/audit-logs`, `/admin/data-sources` |

`GET /api/health` is liveness (no dependencies touched). `GET /api/ready` checks the database and the pgvector extension and returns `503` when either is unavailable, so orchestrators gate traffic on it.

## 9. Authentication & sessions

Access tokens are short-lived JWTs (HS256, 12 h default). Refresh tokens are **single-use, rotating, and stored only as SHA-256 hashes** in `refresh_tokens`.

```
login ──▶ Set-Cookie: orbit_rt=<user-id>.<random>; HttpOnly; SameSite=Lax; Path=/api/v1/auth
refresh ──▶ verify hash → mark used → issue a new one
replay of a used token ──▶ revoked: every session for that user is revoked
```

Reuse detection is the point: a stolen refresh cookie that gets replayed after the legitimate client rotated it will revoke the whole family and force re-authentication. This is verified by `test_refresh_rotation_and_reuse_detection`.

Passwords are hashed with **argon2id**. Login failures are uniform ("Invalid email or password") to prevent user enumeration.

## 10. Roles & permissions

Six roles. Capabilities are checked **on the backend** on every mutating endpoint; the frontend hides controls but is never the authority.

| Capability | Owner | Admin | Plant manager | Maintenance engineer | Quality inspector | Analyst |
|---|:--:|:--:|:--:|:--:|:--:|:--:|
| Read everything (`org:read`) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Inspect & review (`inspection:*`) | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| Write assets/telemetry | ✓ | ✓ | ✓ | ✓ | — | — |
| Manage tasks & assign | ✓ | ✓ | ✓ | ✓ | — | — |
| Read member roster (`admin:read`) | ✓ | ✓ | ✓ | — | — | — |
| Read audit log (`audit:read`) | ✓ | ✓ | ✓ | — | — | — |
| Invite / change roles (`*`) | ✓ | ✓ | — | — | — | — |

Every test-role × forbidden-action pair is exercised in `app/tests/test_rbac.py`.

## 11. The Vision module

**Task.** Given a surface image, decide pass / review / fail and localise the defect.

**Model.** `msdd-cls-v1` — gradient-boosted images classifier plus a tile-level detector over shared 64×64 tile features. CPU-only, 0.5 MB of joblib, no GPU required. Trained on the MSDD metal-surface defect dataset (see §21).

**Pipeline.** `upload → magic/mime/size validation → decode → resize guard → tile extraction → classifier → tile detection → heatmap → threshold policy → persist image (checksummed) → persist predictions → provenance`.

**Honest about categories.** The model was trained on six defect types (Dark Spot, Fold, Oxidation, Porosity, Scratch, Stain) on *machined metal surfaces*. It is not a general defect detector. If a profile requests a model that is not present, the inspection is persisted with `decision = "unsupported"`, the reason, and **no scores** — rather than returning a fabricated guess or dropping the record.

**Human review.** Every inspection can be confirmed, rejected or sent for rework with notes. The verdict is stored with the reviewer and appears in the audit trail.

**Export.** Per-inspection CSV (predictions, boxes, confidence, model version) and PDF reports.

Full metrics in §20 and the [model card](docs/model-cards/vision-defect-classifier.md).

## 12. The Predict module

**Ingestion.** Three paths: manual single-point entry, wide-format CSV import (validated, row-level rejection reasons), and batch history. Every ingestion writes a batch record with a data-quality report: rows accepted/rejected, missing channels, timestamp gaps, and whether the data is simulated.

**Anomaly screening.** The scorer is a *calibrated* fusion of two views of a rolling window:

```
z_view      = max robust z-score (median / MAD) across channels
forest_view = IsolationForest decision function over rolling features
score       = 0.6 · percentileRank(forest_view) + 0.4 · percentileRank(z_view)
```

Both ranks are taken against **the asset's own baseline distribution**, not a fixed offset. Severity bands come from `ANOMALY_SCORE_THRESHOLDS` (default `0.85,0.90,0.94`).

Two properties matter and are tested:

- **No saturation.** An earlier implementation normalised against a fixed offset and every baseline window scored ≈1.0. The percentile calibration fixed it; `test_healthy_scores_are_not_saturated` guards the regression.
- **No single-sample alarms.** An anomaly event is only recorded after **two consecutive** alerting windows. Isolated spikes remain visible in the series but do not create an event. This is `prev_flag` in `services/telemetry.py`.

The event payload carries the score, severity, contributing signals with their z-scores, the model key/version, and an explicit limitations string. **The score is not a failure probability** — the interface says so next to the number.

**RUL.** Not shipped. See §24.

## 13. The Twin module

A React-Three-Fiber scene renders the plant from database rows: `digital_twin_layouts` hold the floor dimensions, `digital_twin_objects` place machines by x/z coordinate and rotation.

- Machines are coloured by status; `critical` assets pulse.
- Click a machine to select it; the panel shows live status, open anomalies and a link to the asset page.
- Nothing is decorative: if a machine is not in the layout table, it is not in the scene.

The layout is a **sample arrangement, labelled as such** — it is not a surveyed drawing of a real plant.

## 14. The Intelligence module

Retrieval-augmented answers over the organisation's own documents.

- **Grounding.** Documents are chunked, embedded to 768 dimensions, and stored in pgvector. Retrieval returns the top-k chunks scoped to the organisation.
- **Citations.** Every answer cites document title, page and similarity. No citation, no claim.
- **Refusal.** Below `ASSISTANT_MIN_SIMILARITY`, or when no chunk clears the bar, the assistant refuses: *"The available documents do not contain enough evidence to answer this question."* It does not guess. This is tested with an out-of-corpus question (`test_refuses_question_outside_corpus`).
- **Embedder.** Default is a deterministic IDF-weighted hashing embedder (`orbit-idf-hashing-768-v1`) that runs offline. An OpenAI embedder is available for deployments that configure a key; the provider is recorded per document so retrieval stays traceable.
- **Provider.** Default answer synthesis is extractive (offline, deterministic). `LLM_PROVIDER=openai` switches to a hosted model with a safety system prompt; the deployment's choice is visible in the answer metadata.

Retrieval quality is measured, not assumed — see §20.

## 15. Operations & maintenance workflow

Tasks move through a real state machine:

```
open ──▶ acknowledged ──▶ in_progress ──▶ resolved ──▶ closed
  │            │               │
  │            └──▶ awaiting_parts ──┘
  └──▶ rejected
```

Invalid transitions are rejected by the backend with a `4xx`, not silently accepted. Tasks carry assignee, priority, due date, linked asset, linked inspection/anomaly, comments, per-task audit and notification creation.

## 16. Reports

Six report kinds, each available as **PDF** and **CSV**, generated from live records at request time:

`machine_health` · `inspection` · `anomaly` · `maintenance` · `facility_reliability` · `activity`

Every PDF opens with the reporting period, the models and versions that produced the data, and a limitations section. Demo reports state how many covered assets are demonstration assets. Report records are stored so a generated report can be re-downloaded and audited.

## 17. Design system

A dark industrial palette — no purple anywhere:

| Token | Hex | Use |
|---|---|---|
| graphite | `#151B1D` | page background |
| charcoal | `#20292B` | cards and surfaces |
| teal | `#19B7A5` | primary action, healthy state |
| lime | `#B7D84B` | positive accent |
| warm white | `#F4F4EE` | primary text |
| amber | `#E5A93D` | attention / medium severity |
| coral | `#E46D56` | critical / failure |
| slate | `#718083` | secondary text |

Rules the interface follows: no placeholder cards, no dead buttons, every number carries its unit or qualifier, demo data is always chipped `DEMO`, and severity is never communicated by colour alone.

## 18. Configuration

All configuration is environment-driven and documented in [`.env.example`](.env.example). The settings that most affect behaviour:

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | local postgres | must point at a database with `vector` installed |
| `JWT_SECRET` | — | **production refuses to boot with the default** |
| `ENVIRONMENT` | `development` | `production` enforces secret strength and demo-off defaults |
| `DEMO_MODE` | `true` | controls the demo banner and seed availability |
| `ANOMALY_SCORE_THRESHOLDS` | `0.85,0.90,0.94` | low/medium/high cut points |
| `ASSISTANT_MIN_SIMILARITY` | `0.12` | refusal floor for the assistant |
| `LLM_PROVIDER` | `extractive` | or `openai` with `OPENAI_API_KEY` |
| `COOKIE_SECURE` | `false` | set `true` when served over HTTPS |
| `STORAGE_ROOT` | `./data/storage` | uploaded images and generated reports |

## 19. Testing

| Suite | Command | Result |
|---|---|---|
| Backend unit + API | `pytest` | **34 passed, 1 skipped** |
| Frontend unit | `npx vitest run` | **16 passed** |
| Type check | `npx tsc --noEmit` | clean |
| Lint | `ruff check backend ml` | clean |
| Production build | `npm run build` | 14 routes compiled |
| End-to-end API smoke | `./scripts/smoke_test.sh` | **40 passed, 0 failed** |

The skipped backend test is an asset-dependent RBAC case that self-skips when the throwaway test organisation has no assets.

What the suite deliberately covers beyond the happy path: refresh-token rotation and replay, role × forbidden-action matrices, cross-organisation read attempts, the anomaly scorer's non-saturation and healthy-vs-faulty separation invariants, evaluation/serving parity, and RAG refusal.

The smoke test (`scripts/smoke_test.sh`) exercises every module against a running server with a real login, and is wired into CI's Compose job.

## 20. Evaluation results

All numbers below are produced by scripts in `ml/evaluation/` and stored under `ml/artifacts/`. **The JSON artifacts are the source of truth**; this table is a summary.

### Vision — `msdd-cls-v1`

| Metric | Test value |
|---|---|
| Image AUROC | **0.9008** |
| Average precision | 0.98 |
| Pass/fail precision / recall / F1 | 0.905 / 0.912 / **0.908** |
| Tile-level AUROC | 0.9545 |
| Defect-type accuracy (when both GT and prediction are defective) | 0.605 |
| Tile recall @ threshold 0.4 | 0.745 · image hit rate 0.816 · mean IoU 0.491 |
| Training cost | 226 s, CPU-only, 0.5 MB artifact |

The defect-*type* head is weak on Fold (F1 0.222) and Oxidation (0.200); the pass/fail decision is strong. The model card says this plainly.

### Anomaly screening — `orbit-anomaly-v1`

**NASA C-MAPSS FD001** (12,096 windows, 1.02% positive = true RUL ≤ 20 cycles):

| Metric | Value |
|---|---|
| AUROC | **0.9421** |
| Average precision | 0.0808 |

Window-level precision is low because the test set is dominated by healthy life; the operationally meaningful view is trajectory-level:

| Trajectory metric | Value |
|---|---|
| Units ending ≤30 cycles from failure | 25 |
| Of those, flagged ≥15 cycles early | **25 / 25** |
| Median lead time before trajectory end | **186 cycles** |
| Healthy-window false-alert rate (RUL > 60), @ 0.94 | **19.4%** |
| Deep-failure window hit rate, @ 0.94 | **100%** |

Operating-point trade-off (fit on the demo plant's cadence, reported honestly):

| Threshold | Healthy FP | Deep-failure hit |
|---|---|---|
| 0.90 | 27.1% | 100% |
| **0.94 (shipped)** | **19.4%** | **100%** |
| 0.98 | 7.8% | 98.8% |

**UCI AI4I 2020**: AUROC 0.7343, AP 0.0788 — a harder dataset with simulation-derived labels, reported as-is.

**Simulator validation** (demonstration only, not a benchmark): all four injected faults were detected after onset (lag 62–179 samples at 15-minute cadence), with **one** shared pre-onset false alarm across ~880 healthy samples per series. The pre-onset spans are byte-identical across faults, which is why the false alarm is the same sample in every series — the validation now reports it as such instead of hiding it.

### Retrieval (RAG) — `orbit-idf-hashing-768-v1`

Labelled set of 12 questions over the 4-document demo corpus (12 chunks):

| Embedder | hit@1 | MRR@5 | nDCG@5 |
|---|---|---|---|
| `orbit-hashing-768-v1` (no IDF) | 0.92 | 0.944 | 0.716 |
| **`orbit-idf-hashing-768-v1` (shipped)** | **0.92** | **0.958** | **0.792** |

This is a small labelled set on a fictional corpus. It shows the IDF weighting improves ranking; it is **not** evidence of general enterprise-RAG accuracy, and the artifact says so in its `caveat` field.

## 21. Datasets & licences

| Dataset | Use | Licence | Notes |
|---|---|---|---|
| **MSDD** metal-surface defect (`rltjr/metal-surface-defect-v1` on HF) | vision training/eval | **CC BY 4.0** | 1,495 images, 512², six defect classes; part-level split 1195/150/150 with no leakage. Cleaned re-split of MSDD-Prompt-Learning; verify upstream terms before commercial reliance. |
| **NASA C-MAPSS FD001** | anomaly evaluation | NASA public data (attribution) | Turbofan degradation; used for screening evaluation only, **not** RUL. |
| **UCI AI4I 2020** | anomaly evaluation | **CC BY 4.0** | Synthetic predictive-maintenance dataset; failure labels are simulation-derived. |

Datasets are **never committed** — `ml/data/raw/` is gitignored and populated by download scripts. The trained vision artifact is committed (0.5 MB); the licence chosen for ORBIT itself was selected only after checking these upstream terms — see §26.

## 22. Security model

- **Organisation isolation is server-side.** Every query is scoped by `organisation_id` taken from the authenticated principal, never from the request body. The `X-Organisation-Id` header can only select an organisation the user is a member of; anything else is rejected. `test_privacy_no_cross_org_read` and `test_org_header_must_match_membership` cover this.
- **RBAC on the backend.** Mutating endpoints declare a capability; the UI merely hides what the API would refuse.
- **Secrets.** `.env` is gitignored; production refuses to start with the default `JWT_SECRET`; no secrets are exposed to the browser — the Next.js app proxies `/api/*` server-side and the browser never sees an API key or internal URL.
- **Sessions.** HttpOnly, SameSite=Lax refresh cookies with server-side hashed storage, single-use rotation, replay revocation.
- **Uploads.** Content-type and magic-byte validation, size limits, decode-or-reject, checksummed storage.
- **Audit.** Security-relevant actions (login, role change, inspection create/review, report generation, anomaly status, task transitions) are written to `audit_logs` with actor, entity, IP and metadata.
- **Rate limiting** middleware with per-client buckets.
- **Structured logs** redact tokens and passwords.

Full detail, including the threat model and what is *not* covered, in [`docs/security.md`](docs/security.md).

## 23. Deployment

The code is published at <https://github.com/okwedavid/orbit-industrial-intelligence>.
Four supported shapes, each documented with its verification status in
[`docs/deployment.md`](docs/deployment.md):

1. **Native** — verified end-to-end during development.
2. **Docker Compose** (`infra/docker-compose.yml`) — API image, web image, Postgres + pgvector, Redis and a scheduler worker.
3. **Render Blueprint** (`infra/render.yaml`) — free-tier database, API and web services. Recipe and gotchas in [`docs/deploy-render.md`](docs/deploy-render.md).
4. **Single container, no card required** (`infra/space/`) — Postgres 17 + pgvector, the API and the web app in one image, one public port. The entrypoint has been executed against a cold volume and passes (`initdb` → migrations → API → web → seed).

**No instance is currently reachable on the public internet**, and this README
does not claim one is. Both attempted hosts were blocked by an account-level
payment requirement rather than by anything in this repository; the exact
messages are quoted in the handoff report, §20.

## 24. Known limitations

These are stated plainly because the alternative is lying by omission.

**Data and models**

- No RUL model is shipped. C-MAPSS supports degradation *screening*; estimating remaining life reliably needs run-to-failure data from the target asset class, and the evaluation shows window-level precision too low to justify a countdown.
- Anomaly thresholds were calibrated on research datasets and the demo plant. A real plant must re-fit baselines per asset and re-tune the trade-off against its own tolerance for false alarms. At 0.94 the published healthy-window false-alert rate is 19.4% — acceptable for advisory screening with human review, not for automatic shutdowns.
- The vision model covers machined metal surfaces only, and its defect-*type* head is weak on two of six classes.
- The retrieval evaluation is small (n=12) and on a fictional corpus.
- AI4I labels are simulation-derived.

**Engineering**

- Docker images were authored; the single-container entrypoint (`infra/space/start.sh`) was executed against an empty volume and passed, but no image has been built on a Docker host because the development sandbox has no daemon. CI is configured to build and smoke-test them once GitHub Actions is unblocked.
- OCR for scanned PDFs is guarded but not enabled (no Tesseract in the build environment); image-only PDFs produce a clear error rather than a silent empty index.
- The scheduler is a single process with database-leased jobs. It is not a distributed queue.
- No multi-region replication, no horizontal sharding, no built-in SSO/SAML.
- Torch was deliberately excluded from the runtime to fit an ~2 GB machine; the shipped models are CPU scikit-learn artifacts.

## 25. Roadmap

Ordered by what would most improve trustworthiness, not by what is most fun:

1. **Label collection with a real plant** — the single biggest improvement to every model.
2. **Per-asset threshold auto-tuning** driven by observed operator feedback (confirm/dismiss rates).
3. **Vision**: expand defect classes and add a proper segmentation head; retrain with cross-validation on the type head specifically.
4. **RUL** only once run-to-failure data from the target asset class exists, with a documented validation protocol.
5. **Queue-based workers** if scan volume outgrows the scheduler.
6. **SSO/SAML** and SCIM for enterprise identity.
7. **Nigeria-specific operability**: offline-tolerant edge ingestion, low-bandwidth mode, local-language document support.

## 26. Licence & attribution

ORBIT's source is released under the **Apache License 2.0** — chosen after verifying that the bundled dependencies (FastAPI, SQLAlchemy, Alembic, scikit-learn, OpenCV, Three.js, Next.js, React) are permissively licensed and compatible, and that the trained vision artifact derives only from **CC BY 4.0** MSDD data, whose attribution is reproduced in the model card. Apache 2.0 was preferred over MIT for its explicit patent grant and trademark clause, which matter for a platform intended for commercial industrial deployment.

**Attribution**

- Metal-surface defect dataset: MSDD via `rltjr/metal-surface-defect-v1` (CC BY 4.0), a cleaned re-split of MSDD-Prompt-Learning.
- NASA C-MAPSS turbofan degradation data, NASA Prognostics Center of Excellence.
- AI4I 2020 Predictive Maintenance Dataset, UCI Machine Learning Repository (CC BY 4.0).

See [`LICENSE`](LICENSE) and [`docs/attribution.md`](docs/attribution.md). No third-party rights are granted beyond what those licences permit.

---

<div align="center">

**ORBIT** — built to be believed, not just demoed.

</div>

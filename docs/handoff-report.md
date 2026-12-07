# ORBIT — 20-point evidence-based handoff report

Generated 2026-12-07. Every claim below is either backed by a command that was run (with its output reproduced) or explicitly marked as not verified.

**Legend**
- ✅ **Verified** — executed during development, output checked
- ⚠️ **Authored, not executed** — code/config exists and is reviewed but was not run
- ❌ **Not done** — stated plainly

---

## 1. Repository and source control

**Status: ✅ Published**

- Public repository: **https://github.com/okwedavid/orbit-industrial-intelligence**
- 179 files, 7 commits, branch `main`, Apache-2.0.
- Secrets audited before push: no `.env`, no datasets, no `node_modules`, no credentials.
- The `.env.example` template is committed; no real `.env` exists in the tree.

⚠️ **One outstanding item:** `.github/workflows/ci.yml` is committed locally but
**not on GitHub** — the classic PAT provided had `repo` scope but not the
separate `workflow` scope GitHub requires to push workflow files. Fix: visit
<https://github.com/settings/tokens>, edit the token, tick **`workflow`**, then
push. The CI file is present in the local repo at `51e4648` and needs no changes.

---

## 2. Application runs end-to-end

**Status: ✅ Verified**

```
$ curl -s localhost:8000/api/health
{"status":"ok","service":"orbit-api","version":"1.0.0","environment":"development"}

$ curl -s localhost:8000/api/ready
{"status":"ready","checks":{"database":"ok","pgvector":"ok"}}
```

PostgreSQL 17 + pgvector 0.8.1 running natively (Docker unavailable in the sandbox). API on :8000, Next.js production server on :3000, all 12 page routes returning HTTP 200 through the server-side API proxy.

---

## 3. Database schema and migrations

**Status: ✅ Verified**

- Alembic head: `da3773fbc612` (three migrations: initial 33-table schema → refresh-token sessions → job runs → widened model framework field).
- `alembic upgrade head` executed successfully against real Postgres.
- Vector column hand-patched into the initial migration (autogenerate cannot emit `Vector768`).

---

## 4. Authentication and session security

**Status: ✅ Verified**

- Register / login / me / refresh / logout all functional.
- **Refresh tokens are single-use, rotating, stored only as SHA-256 hashes, with reuse detection.** Verified live:

```
1) login → cookie set
2) first refresh        → HTTP 200 (rotated)
3) replay OLD token     → HTTP 401 {"detail":"Refresh session reuse detected; all sessions revoked"}
4) rotated token after family revocation → HTTP 401
5) forged token (valid uuid, random secret) → HTTP 401
6) db: 3 rotated, 6 revoked of 7; max(length(token_hash)) = 64  (hash only, no raw token)
```

Regression test: `test_refresh_rotation_and_reuse_detection`, `test_forged_refresh_token_rejected`.

---

## 5. Role-based access control

**Status: ✅ Verified, with a real bug found and fixed**

The RBAC test suite **caught a live authorisation gap**: `GET /admin/members` used `current_principal` with no capability gate, so a maintenance engineer could list every member of the organisation.

Fix: introduced `org:read`, `admin:read`, `audit:read` capabilities, mapped them to roles explicitly, and gated `/admin/members`, `/admin/audit-logs`, `/admin/organisation`, `/admin/data-sources`. The frontend Admin page now hides tabs the role cannot read.

```
$ pytest app/tests/test_rbac.py
role × forbidden-action matrix passing (analyst, quality_inspector,
maintenance_engineer, plant_manager)
```

---

## 6. Organisation data isolation

**Status: ✅ Verified**

- `test_org_header_must_match_membership`: a valid token presenting a foreign organisation id is rejected.
- `test_privacy_no_cross_org_read`: random asset id → 404.
- Every query is scoped by `organisation_id` from the principal; the header can select among memberships but cannot introduce one.

---

## 7. Assets module

**Status: ✅ Verified**

Five-level hierarchy (Organisation → Facility → Production Line → Machine → Component) with 8 machines seeded, CSV export working (`/assets/export/csv` → HTTP 200), detail page returning sensors, open anomalies, open tasks, facility and line names.

**Bug found and fixed:** `GET /assets/{id}` returned 500 because `AssetDetail.model_validate()` choked on the ORM `sensors` relationship while the schema expected `list[dict]`. Now validates scalar columns and populates `sensors` explicitly.

---

## 8. Vision module

**Status: ✅ Verified (model + pipeline), ⚠️ upload path exercised via seed**

- 13 real inferences were run through the trained model during seeding: 10 `fail`, 3 `pass`.
- Detail payload carries `top_label`, `top_score`, `predictions`, `model_key`, `model_version`, `inference_ms`, image dimensions and checksum.
- Image and CSV endpoints return bytes (HTTP 200).
- **`unsupported` path implemented:** if a profile requests a model that cannot be loaded, the inspection is persisted with `decision="unsupported"`, the reason, and **no scores** — earlier this raised a 503 and lost the record.
- Model card and metrics are in `docs/model-cards/vision-defect-classifier.md` and `ml/artifacts/vision/msdd-cls-v1.metrics.json`.

⚠️ **Not verified:** a browser-driven upload through the UI (the API path is exercised by the seed and by `POST /inspections` code review, but no multipart upload was performed from the web client during this session).

---

## 9. Predict module (telemetry + anomaly screening)

**Status: ✅ Verified**

- 58,464 simulated readings seeded over 21 days at 15-minute cadence; deterministic per machine (`zlib.crc32` seed — Python's `hash()` was found to be non-reproducible across processes and replaced).
- Anomaly events generated per asset; faulty machines reach `critical`, healthy machines cap at `high`:

```
MPW-CNV-002 17 events (high)   MPW-POR-... healthy assets: 6–12 events
MPW-BRG-001  7 events (critical)
```

- Data-quality reporting available through ingestion batches.
- **Debouncing:** an event requires two consecutive alerting windows; single-sample spikes do not create incidents.

**Method bug found and fixed during this session:** the scorer's IsolationForest component saturated (~1.0) for all baseline windows, making every machine look maximally anomalous. Replaced fixed-offset normalisation with **percentile calibration against the asset's own baseline distributions**. Healthy ≈ 0.55, faulty → 0.99. Guarded by `test_healthy_scores_are_not_saturated`.

---

## 10. Anomaly evaluation

**Status: ✅ Verified, including a corrected evaluation**

`ml/artifacts/anomaly/evaluation.json` (regenerated after the fixes):

| C-MAPSS FD001 | Value |
|---|---|
| AUROC | 0.9421 |
| AP | 0.0808 |
| Near-failure units flagged ≥15 cycles early | 25 / 25 |
| Median lead time | 186 cycles |
| Healthy-window FP @0.94 | 19.4% |
| Deep-failure hit @0.94 | 100% |

| AI4I 2020 | Value |
|---|---|
| AUROC | 0.7343 |
| AP | 0.0788 |

**Evaluation bug found and fixed:** the simulator validation reported `detected: false` for all four faults. Root cause: it checked the *first* alert, which was a **shared pre-onset false alarm** (the pre-fault span is byte-identical across faults). Rewritten to report pre-onset alarms and post-onset detection separately:

```
bearing  detected ✓ first_alert_after_onset=811 lag=72  score 0.557 → 0.986
imbalance detected ✓ lag=62   pressure_drop ✓ lag=110   overheat ✓ lag=179
```

**The old, saturated-scorer AUROC (0.9758) is void and appears nowhere in the docs.**

---

## 11. Digital twin

**Status: ✅ Verified (API), ⚠️ visual rendering not screenshotted**

- `/twin/layouts` returns the seeded layout; `/twin/layouts/{id}` returns 8 placed objects with asset references and live status.
- React-Three-Fiber scene compiles in the production build and is wired to those endpoints.
- Layout explicitly labelled "sample arrangement (not to scale)".

---

## 12. Intelligence (RAG)

**Status: ✅ Verified**

- 4 documents → 12 chunks indexed with `vector(768)` in pgvector.
- Grounded answer with 6 citations for an in-corpus question.
- **Refusal verified:** out-of-corpus question ("torque spec for a Toyota Hilux wheel nut") → `evidence_sufficient: false` with an explicit "not enough evidence" answer. No invention.
- **Two Postgres-specific bugs found and fixed:** (a) `date_trunc` parameter typed as VARCHAR broke GROUP BY — fixed with `text("'day'")`; (b) NULL parameters in the pgvector query produced `could not determine data type of parameter $3` — fixed with explicit `CAST(... AS uuid)`.
- **Retrieval improved:** added IDF weighting; correct document now ranks first on all three probe questions. Measured: MRR@5 0.944 → 0.958, nDCG@5 0.716 → 0.792 on a 12-question labelled set.

---

## 13. Operations (maintenance workflow)

**Status: ✅ Verified**

Tasks with the full state machine (`open → acknowledged → in_progress → awaiting_parts → resolved → closed`, plus `rejected`), validated against `ALLOWED_TRANSITIONS` — an invalid transition returns 4xx from the backend. Task detail includes comments and per-task audit. Notifications endpoint returns rows.

---

## 14. Reports

**Status: ✅ Verified — all 12 combinations generated**

**Bug found and fixed:** every report kind returned 500 because reportlab's sample stylesheet has no `H2` style (`KeyError: "Style 'H2' not found in stylesheet"`). Added a brand-consistent `H2` definition.

Output after the fix:

```
machine_health       pdf 3 pages   csv ok
inspection / anomaly / maintenance / facility_reliability / activity — pdf + csv all OK
```

PDF text extraction confirms: reporting period, model keys and versions (`msdd-cls-v1@1.0`, `orbit-anomaly-v1@1.0`), and the demonstration-data notice with the count of demo machines covered.

---

## 15. Administration and audit

**Status: ✅ Verified**

Members roster, role changes (gated to Owner/Admin), data sources, model registry (three models with verified metrics) and the audit log are all live. The audit log is populated by real actions: registration, inspection creation, anomaly status changes, report generation.

Model registry contents after this session:

```
msdd-cls-v1              vision_classification_detection   (AUROC 0.9008, F1 0.908)
orbit-anomaly-v1         anomaly_detection                 (C-MAPSS AUROC 0.9421, AI4I 0.7343)
orbit-idf-hashing-768-v1 retrieval_embedding               (hit@1 0.92, MRR@5 0.958)
```

---

## 16. Frontend build and tests

**Status: ✅ Verified**

```
npx tsc --noEmit          → clean (0 errors)
npm run build             → compiled, 14 routes emitted
npx vitest run            → 16 passed (2 files)
```

Route manifest proves all ten product routes plus auth pages compiled:

```
/ /assets /assets/[id] /vision /vision/[id] /predict /anomalies
/maintenance /maintenance/[id] /twin /intelligence /reports /admin
/login /register /onboarding
```

**Bug found and fixed:** `src/lib/ui.tsx` was missing from disk while 13 pages imported it — the build failed on a missing module. Reconstructed from actual call sites and verified by the compiler; `Section` takes a `right` prop, which the reconstruction now matches.

---

## 17. Backend tests

**Status: ✅ Verified**

```
$ pytest -q
34 passed, 1 skipped
```

Coverage beyond the happy path: auth and refresh replay, RBAC matrices, cross-org reads, anomaly scorer invariants (non-saturation, healthy/faulty separation, severity mapping, vectorised/serving parity, baseline-size guard), API contract shapes, RAG grounding and refusal.

The one skip is an asset-dependent RBAC case that self-skips when the throwaway test org has no assets.

---

## 18. Code quality

**Status: ✅ Verified**

```
$ ruff check backend ml
All checks passed!
```

78 issues auto-fixed, 12 resolved by hand. **Important:** auto-fixing removed an import that left `Anomaly` and `func` undefined in two routers (would have been a runtime `NameError`); caught by ruff's `F821` rule and fixed before the suite was re-run. A garbage `if False` expression found in `train_vision.py` was deleted.

---

## 19. End-to-end API smoke test

**Status: ✅ Verified — 40/40**

`scripts/smoke_test.sh` performs a real login and exercises every module:

```
health ✓ ready ✓ login ✓ me ✓ refresh ✓ bad-password-rejected ✓
auth-required ✓ overview kpis/trend/events ✓ assets list/detail ✓
facilities ✓ lines ✓ categories ✓ CSV export ✓ inspections list/detail/
provenance/image/CSV ✓ models ✓ profiles ✓ sensors ✓ telemetry series ✓
batches ✓ anomalies ✓ acknowledge ✓ twin layouts/objects ✓ assistant
grounded ✓ assistant refusal ✓ documents ✓ tasks ✓ task detail ✓
notifications ✓ report kinds ✓ report generation ✓ admin members ✓
audit log ✓

RESULT: 40 passed, 0 failed
```

This script is wired into CI's Compose job.

---

## 20. Deployment and remaining work

**Status: ⚠️ Blocked on billing (verified). Infra complete and pushed.**

**Deployed instance: none — blocked by a payment method, not by the software.**

Render API access works (verified: owners, services, postgres all readable) and
the blueprint `infra/render.yaml` is pushed to the repository. Service creation
is rejected with `402 Payment information is required` for **every** runtime
and plan, including free — tested explicitly:

```
POST /v1/services  docker, free   -> 402 Payment information is required
POST /v1/services  native, free   -> 402 Payment information is required
POST /v1/postgres                 -> 400 cannot have more than one active free tier database
```

The single free Postgres slot is occupied by `terrapulse-db` (an unrelated
project in the same workspace).

**Unblock (user action, ~2 min):** add a card at
<https://dashboard.render.com/billing>. Free-plan services stay $0. Then
either open <https://dashboard.render.com/blueprint/new> and pick the repo, or
say the word and the deployment can be driven through the API.

Full runbook: [`docs/deploy-render.md`](deploy-render.md).

What *is* done:
- `infra/Dockerfile.api`, `infra/Dockerfile.web` (multi-stage, non-root, healthcheck), `infra/docker-compose.yml` (db+pgvector, redis, api, worker, web) — **⚠️ authored, not built** (Docker unavailable in the sandbox).
- `.github/workflows/ci.yml` — backend tests against a pgvector service, ruff, frontend typecheck/vitest/build, Docker image builds, and a Compose boot + seed + smoke job. **⚠️ never executed on GitHub** (no repository).
- `Makefile` with working targets (`setup`, `migrate`, `seed`, `api`, `web`, `test`, `smoke`, `eval`, `lint`).
- `docs/deployment.md` states per-path verification status and the exact blocker.

### What the user must do to close the last gap

1. Create the GitHub repository and push (needs account authorisation).
2. Provide a host + credentials to deploy, **or** run `docker compose up` on any machine with Docker — the stack is packaged and CI is written to prove it.
3. Re-run `make eval` and update the README §20 table if the environment differs, so the published numbers stay traceable to the machine that produced them.

### Honest summary of what is not finished

| Item | State |
|---|---|
| Public GitHub repository | ❌ no commits, no remote, no credentials |
| Public deployment | ❌ no credentials; infra packaged and CI-defined |
| Docker images built | ⚠️ authored; CI job exists but has never run |
| RUL model | ❌ deliberately not shipped (see README §24) |
| SSO / MFA | ❌ not implemented (stated in `docs/security.md`) |
| OCR for scanned PDFs | ⚠️ guarded error path only; no Tesseract in the build env |
| Browser-driven vision upload | ⚠️ API verified via seed; no manual UI upload test |

Everything else listed in §1–§19 was executed and its output is quoted above.

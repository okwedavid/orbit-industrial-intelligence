# Changelog

All notable changes to ORBIT. Dates are UTC.

## [1.0.0] — 2026-12-07

First complete build. Demonstrated natively against PostgreSQL 17 + pgvector;
Docker and cloud deployment paths are authored but were not executed in the
build environment (see `docs/deployment.md`).

### Added

**Platform**
- Organisation-scoped FastAPI backend (`/api/v1`) with 35-table schema and four Alembic migrations.
- Next.js 14 web app, 13 routes, production standalone build.
- Refresh-token sessions: single-use rotation, SHA-256 storage, replay detection with family revocation.
- Six-role RBAC enforced on the backend, plus `org:read` / `admin:read` / `audit:read` capabilities.
- Audit logging, notifications, rate limiting, structured redacting logs.
- Background scheduler (`python -m app.workers.scheduler`) with DB-leased jobs.

**Modules**
- Overview: live DB aggregates and demo-mode indicator.
- Assets: five-level hierarchy, CRUD, CSV import/export, detail view.
- Vision: upload → validate → infer → overlay → review → history; honest `unsupported` records.
- Predict: manual/CSV/batch ingestion with data-quality reports; calibrated anomaly screening.
- Twin: React-Three-Fiber layout driven by database rows.
- Intelligence: pgvector RAG with citations and explicit refusal.
- Operations: maintenance task state machine, comments, audit.
- Reports: six kinds as PDF and CSV from live records.
- Administration: members, roles, data sources, model registry, audit log.

**ML**
- `msdd-cls-v1` vision model — test AUROC 0.9008, decision F1 0.908.
- `orbit-anomaly-v1` — percentile-calibrated fusion; C-MAPSS AUROC 0.9421, 25/25 near-failure units flagged early.
- `orbit-idf-hashing-768-v1` retrieval embedder — MRR@5 0.958 on the demo corpus.
- Evaluation scripts for vision, anomaly (dataset + simulator) and retrieval, with artifacts committed as evidence.

**Tooling & docs**
- Makefile, CI (tests, lint, typecheck, image builds, Compose smoke), `.env.example`, `.gitignore`.
- README (26 sections), model cards, architecture, API reference, security, deployment, evaluation, attribution, handoff report, AGENTS.md.
- API smoke test covering 40 assertions across every module.

### Fixed during development (kept because they are instructive)

- **Anomaly forest saturation** — fixed-offset normalisation made every baseline window score ≈1.0. Replaced with percentile calibration against baseline distributions; regression-tested.
- **Non-deterministic seed data** — Python's per-process `hash()` made every reseed produce different telemetry. Replaced with `zlib.crc32`.
- **Postgres `date_trunc` grouping** — parameter typed VARCHAR broke `GROUP BY`; only fails on real Postgres, not SQLite.
- **pgvector NULL parameter typing** — `could not determine data type of parameter $3`; fixed with explicit casts.
- **Missing `H2` style** — all six report kinds returned 500 from reportlab.
- **Asset detail 500** — ORM relationship validated against a `list[dict]` schema field.
- **RBAC gap** — `GET /admin/members` had no capability gate; found by the test suite.
- **Simulator validation false negative** — a shared pre-onset false alarm masked post-onset detection; the check now reports both.
- **Missing `ui.tsx`** — 13 pages imported a module that was absent from disk; reconstructed and compiler-verified.
- **Unverified refresh flow** — refresh previously accepted any well-formed token; now verified against the stored hash.

### Not included

- RUL model (deliberately — see README §24).
- Public deployment (no credentials available).
- SSO / MFA.

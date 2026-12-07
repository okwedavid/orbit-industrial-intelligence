# AGENTS.md

Guidance for AI coding agents and humans working on this repository.

## The non-negotiables

1. **Never fabricate a metric.** If you cannot measure it, write "not measured". Every number that reaches the UI or the docs must trace to a row, an artifact under `ml/artifacts/`, or a recorded test run. If you change a model, re-run its evaluation and update the artifact before touching the docs.
2. **Never claim an untested feature works.** "Implemented" ≠ "verified". Say which one you mean.
3. **Never mark unverified checklist items complete.** An item is done when a command you ran proves it.
4. **`is_demo` is sacred.** Demonstration data must remain visibly labelled. Never write demo rows into a customer organisation, and never drop the DEMO chip to make a screenshot look better.
5. **No purple.** The palette is in `frontend/tailwind.config.ts`. Adding a hue outside it is a product decision, not a styling one.
6. **Backend enforces, frontend suggests.** Every authorisation check belongs in `app/api/deps.py` capability gates. Hiding a button is not access control.
7. **The anomaly score is not a failure probability.** If you touch any copy around scores, keep that distinction. Do not introduce a percentage that reads like a probability.
8. **No invented manufacturer specs or safety instructions.** The assistant may only cite uploaded documents.

## Repository map

```
backend/app/
  core/        config, security (argon2/JWT), logging
  db/          models (source of truth for schema), session, vector type
  api/v1/      routers — one file per module
  api/deps.py  Principal, CAPABILITIES, require(), audit()
  services/    business logic (crud, telemetry, vision, simulator, rag, reports)
  ml/          anomaly scorer, embeddings, shared vision features
  workers/     scheduler (job_leases in job_runs)
  tests/       pytest suite (needs a real Postgres+pgvector)
ml/
  training/    vision dataset + trainer (shares features with serving)
  evaluation/  anomaly, retrieval, threshold tuning
  artifacts/   JSON metrics ARE committed — they are the evidence
frontend/src/
  lib/         api.ts (fetch wrapper), auth.tsx, ui.tsx (all primitives)
  components/  Shell, Logo, VisionOverlay, TwinScene
  app/(app)/   the ten routes
infra/         Dockerfiles + compose
scripts/       smoke_test.sh
```

## Change recipes

### Add an API endpoint
1. Router in `backend/app/api/v1/<module>.py`.
2. Gate with `Depends(require("<capability>"))` if it mutates anything — check `CAPABILITIES` in `deps.py` and add the capability to the roles that need it.
3. Scope every query by `p.organisation_id`. No exceptions.
4. Add an `audit()` call for security-relevant actions.
5. Add a contract test in `app/tests/test_api_contract.py`.

### Change the schema
```bash
cd backend && alembic revision --autogenerate -m "what and why"
# REVIEW the generated file: autogenerate cannot emit pgvector types.
alembic upgrade head
```
The initial migration was hand-patched for exactly this reason.

### Change a model
1. Retrain / re-evaluate via `make eval` or the specific script.
2. Commit the regenerated JSON artifact — it is the evidence.
3. Update the model card **and** the README §20 table from the artifact, not from memory.
4. If thresholds changed, update `settings.anomaly_score_thresholds` and the anomaly defaults together; `test_severity_thresholds_match_config` will catch drift.

### Touch the anomaly scorer
Run all of `app/tests/test_anomaly_scoring.py` before and after. Two historic bugs live there:
- forest saturation (fixed by percentile calibration — never reintroduce offset normalisation)
- `anomaly_fast.vector_scores` width drift from `_rolling_features` (must stay 6)

### Add a frontend page
1. New route under `app/(app)/`.
2. Compose `PageHeader`, `Section`, `Kpi`, `Tabs`, `Empty`, `ErrorBox`, `Toast` from `lib/ui.tsx`.
3. Every fetch goes through `api()` from `lib/api.ts`.
4. Add a smoke assertion in `scripts/smoke_test.sh` for the endpoint it calls.

## Commands you will need

```bash
make test          # pytest + tsc
make lint          # ruff
make smoke         # 40-point API test against a running server
make eval          # regenerate all ML artifacts
make seed          # reload demo data
```

Start Postgres before tests; they run against a real database because the schema uses pgvector and Postgres-specific SQL (SQLite would hide real bugs — this has bitten the project twice: `date_trunc` and NULL parameter typing).

## Style

- Python: ruff with line length 120. `from __future__ import annotations` at the top of every module.
- TypeScript: strict mode, no `any` in new code where a type is knowable (existing `any` in page loaders is tolerated but should shrink).
- Comments explain *why*, not *what*. A comment that restates the code is noise.

## When you are stuck

If you cannot fix a root cause, say so explicitly and describe what you tried. A known-broken thing documented honestly is worth more than a hidden one. Several of the best decisions in this repository came from writing down exactly why something did not work:
- the forest saturation bug and its fix
- the simulator pre-onset false alarm that was masking real detection
- the failure of the validation sweep to meet its 0.90 hit-rate target

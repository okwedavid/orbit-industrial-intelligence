# Publishing to GitHub

The repository is committed locally on `main` (first commit `f3760a7`, 171 files). It is **not** published: no remote is configured and no GitHub credentials were available in the build environment. This document is the exact sequence to close that gap.

## Why it was not pushed

- No GitHub account credentials or personal access token were present.
- Creating a repository requires the account owner's authorisation; an agent must not fabricate a repository or claim one exists.

## Steps

### 1. Confirm the local tree is clean and safe

```bash
cd orbit-industrial-intelligence   # or wherever the repo is checked out
git status                          # expect: nothing to commit, working tree clean
git log --oneline                   # expect: f3760a7 ORBIT v1.0.0 — ...
```

Confirm secrets and data are excluded:

```bash
git ls-files | grep -E '(^|/)\.env$|node_modules|ml/data/raw|\.venv' || echo "clean"
```

This must print `clean`. If it prints a path, stop and remove it from the index before pushing:

```bash
git rm --cached <path>
```

### 2. Create the repository

Via the web UI (recommended — gives you the exact name required by the brief):

- Name: **`orbit-industrial-intelligence`**
- Visibility: **Public**
- Do **not** initialise with a README, .gitignore or licence — the local repository already has all three.

Or via the CLI, authenticating first:

```bash
gh auth login
gh repo create orbit-industrial-intelligence --public --source=. --remote=origin --push
```

The last command does steps 2 and 4 in one go.

### 3. Add the remote (if using the web UI)

```bash
git remote add origin https://github.com/<your-username>/orbit-industrial-intelligence.git
git branch -M main
```

### 4. Push

```bash
git push -u origin main
```

If the account uses 2FA, use a personal access token as the password, or SSH:

```bash
git remote set-url origin git@github.com:<your-username>/orbit-industrial-intelligence.git
git push -u origin main
```

## After pushing

### Verify the CI runs

`.github/workflows/ci.yml` defines four jobs: `backend` (tests against a pgvector service), `frontend` (typecheck, vitest, build), `docker` (build both images) and `compose-smoke` (boot the stack, seed, run `scripts/smoke_test.sh`). The `docker` and `compose-smoke` jobs have **never executed** — this is their first real test. Watch the Actions tab.

If `compose-smoke` fails, the likely causes are:

| Failure | Likely cause | Fix |
|---|---|---|
| API container exits at start | Alembic error against a fresh DB | check that the initial migration still contains the manual pgvector patch |
| `/api/ready` 503 | `vector` extension not created | the api image should run `CREATE EXTENSION` via migration; verify `infra/Dockerfile.api` ran `alembic upgrade head` |
| seed fails | `ML_ARTIFACTS_DIR` not present in the image | artifacts are committed under `ml/artifacts/` and copied by `COPY ml /app/ml` |
| smoke fails at login | seed did not run, or ran against a different org | check the `compose-smoke` seed step output |

### Add repository metadata

- **Description:** "Industrial intelligence and predictive maintenance platform — asset registry, vision inspection, calibrated anomaly screening, digital twin and document-grounded assistant."
- **Topics:** `predictive-maintenance` `industrial-ai` `computer-vision` `anomaly-detection` `fastapi` `nextjs` `postgresql` `pgvector` `rag` `manufacturing`
- **About / website:** leave empty until a real deployment exists. Do not link a placeholder.

### Optional: attach the model artifact

`ml/artifacts/vision/msdd-cls-v1.joblib` (0.5 MB) is gitignored by design — trained binaries belong in Releases, not the tree. To publish it:

```bash
gh release create v1.0.0 ./ml/artifacts/vision/msdd-cls-v1.joblib \
  --title "ORBIT v1.0.0" \
  --notes "Model artifact for msdd-cls-v1. Metrics in ml/artifacts/vision/msdd-cls-v1.metrics.json."
```

## What must be updated in the docs afterwards

Once the repository exists, replace `<you>` in README §4 with the real owner:

```
git clone https://github.com/<you>/orbit-industrial-intelligence.git
```

And change the handoff report §1 from `⚠️ local repository only` to the verified repository URL — only after `git log` on the remote confirms the push.

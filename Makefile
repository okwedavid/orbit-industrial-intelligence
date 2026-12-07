# ORBIT — Industrial Intelligence & Predictive Maintenance
#
# Everything runs through these targets so local development, CI and the
# Compose deployment all use the same commands.
#
#   make setup      one-time: python deps, node deps, database
#   make dev        API (8000) + web (3000) in the foreground
#   make seed       (re)load demonstration data — clearly labelled DEMO
#   make test       backend unit/API tests + frontend typecheck
#   make eval       regenerate all ML evaluation artifacts
#
# Requires: Python 3.11+, Node 20+, PostgreSQL 15+ with pgvector.
# Docker Compose is the supported path for a packaged run: `make up`.

SHELL := /bin/bash
.DEFAULT_GOAL := help

PY        ?= python3
VENV      ?= .venv
PYTHON    := $(VENV)/bin/python
PIP       := $(VENV)/bin/pip
DATABASE_URL ?= postgresql+psycopg://orbit@127.0.0.1:5432/orbit

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- setup
$(VENV)/bin/activate:
	$(PY) -m venv $(VENV)
	$(PIP) install -q --upgrade pip

install-backend: $(VENV)/bin/activate ## Install backend Python dependencies
	$(PIP) install -q -e backend/[dev]

install-frontend: ## Install frontend dependencies
	cd frontend && npm install --no-audit --no-fund

setup: install-backend install-frontend ## One-time local setup
	@echo "Now create the database (see README §3), then: make migrate && make seed"

# ---------------------------------------------------------------- database
migrate: ## Apply database migrations
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(VENV)/bin/alembic upgrade head

revision: ## Autogenerate a migration (usage: make revision m="message")
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(VENV)/bin/alembic revision --autogenerate -m "$(m)"

seed: ## Load the demonstration dataset (idempotent; --force to reset)
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(PYTHON) -m app.seed

seed-force: ## Wipe and reload demonstration data
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(PYTHON) -m app.seed --force

# ---------------------------------------------------------------- run
api: ## Run the FastAPI server (port 8000)
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(VENV)/bin/uvicorn app.main:app --reload --port 8000

web: ## Run the Next.js app (port 3000)
	cd frontend && npm run dev

dev: ## Note: run `make api` and `make web` in two terminals (or `make up`)
	@echo "Run 'make api' in one terminal and 'make web' in another."

up: ## Docker Compose: database + api + worker + web
	docker compose -f infra/docker-compose.yml up --build

down: ## Stop the Compose stack
	docker compose -f infra/docker-compose.yml down

logs: ## Tail Compose logs
	docker compose -f infra/docker-compose.yml logs -f --tail=100

# ---------------------------------------------------------------- quality
test: ## Backend tests + frontend typecheck
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(VENV)/bin/pytest -q
	cd frontend && npx tsc --noEmit

test-api: ## Backend tests only
	cd backend && DATABASE_URL=$(DATABASE_URL) ../$(VENV)/bin/pytest -q

smoke: ## End-to-end API smoke test against a running server
	./scripts/smoke_test.sh

lint: ## Lint/format check
	$(VENV)/bin/ruff check backend ml

format: ## Autoformat
	$(VENV)/bin/ruff format backend ml

build-web: ## Production build of the web app
	cd frontend && npm run build

# ---------------------------------------------------------------- ml
eval: ## Regenerate every ML evaluation artifact
	cd $(CURDIR) && $(VENV)/bin/python -m ml.evaluation.evaluate_anomaly
	cd $(CURDIR) && $(VENV)/bin/python -m ml.evaluation.evaluate_retrieval

train-vision: ## Retrain the vision defect model from the cached tile features
	cd $(CURDIR) && $(VENV)/bin/python -m ml.training.train_vision

data: ## Download evaluation datasets (MSDD, C-MAPSS, AI4I) into ml/data/raw
	cd $(CURDIR) && $(VENV)/bin/python ml/data/fetch_datasets.py

audit-data: ## Verify dataset layout, splits and licences
	cd $(CURDIR) && $(VENV)/bin/python ml/training/vision_dataset.py ml/data/raw/msdd

.PHONY: help install-backend install-frontend setup migrate revision seed seed-force api web dev up down logs test test-api smoke lint format build-web eval train-vision audit-data data

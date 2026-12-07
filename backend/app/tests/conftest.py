"""Test fixtures. Every test runs against the configured PostgreSQL database
(DATABASE_URL) because the schema uses pgvector and Postgres-specific SQL; the
suite creates an isolated org per run and cleans up after itself.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

# The `ml` package lives at the repo root (training/evaluation code) and is
# imported by tests that check evaluation-serving parity.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://orbit@127.0.0.1:5432/orbit")
os.environ.setdefault("JWT_SECRET", "test-secret-0123456789abcdefghijklmnopqrstuvwxyz")
os.environ.setdefault("ENVIRONMENT", "test")


@pytest.fixture(scope="session")
def client() -> TestClient:
    from app.main import app

    return TestClient(app)


@pytest.fixture(scope="session")
def acct() -> dict:
    """Register a throwaway owner + organisation and return tokens/ids."""
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    email = f"pytest-{uuid.uuid4().hex[:10]}@orbit-pytest.example.com"
    r = c.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "Pytest!Pass2026",
            "full_name": "Pytest Owner",
            "organisation_name": f"Pytest Org {uuid.uuid4().hex[:6]}",
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    return {
        "email": email,
        "password": "Pytest!Pass2026",
        "token": data["access_token"],
        "org": data["active_organisation_id"],
        "user_id": data["user"]["id"],
        "client": c,
    }


@pytest.fixture()
def auth(acct) -> dict:
    return {"Authorization": f"Bearer {acct['token']}", "X-Organisation-Id": acct["org"]}

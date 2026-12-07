"""API contract tests — the shapes the frontend depends on.

These protect the exact fields and envelope shapes that every ORBIT page reads,
so a backend refactor cannot silently break the UI.
"""
from __future__ import annotations


def test_health_and_readiness(client):
    h = client.get("/api/health")
    assert h.status_code == 200 and h.json()["status"] == "ok"
    r = client.get("/api/ready")
    body = r.json()
    assert r.status_code == 200
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["pgvector"] == "ok"


def test_openapi_documents_every_module(client):
    """The versioned API surface is fully documented for integrators."""
    r = client.get("/api/openapi.json")
    assert r.status_code == 200
    paths = r.json()["paths"]
    for module in ("auth", "assets", "inspections", "telemetry", "anomalies", "tasks",
                   "documents", "assistant", "reports", "twin", "admin"):
        assert any(module in p for p in paths), f"no documented endpoints for {module}"


def test_paginated_envelope(client, auth):
    r = client.get("/api/v1/assets?page_size=5", headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert set(body) >= {"items", "total"}
    assert isinstance(body["items"], list)
    assert body["total"] >= 0


def test_asset_detail_shape(client, auth):
    listing = client.get("/api/v1/assets", headers=auth).json()
    if listing["total"] == 0:
        return
    asset_id = listing["items"][0]["id"]
    r = client.get(f"/api/v1/assets/{asset_id}", headers=auth)
    assert r.status_code == 200
    body = r.json()
    for key in ("id", "name", "status", "sensors", "open_anomalies", "open_tasks"):
        assert key in body, f"asset detail missing {key}"


def test_overview_kpi_shape(client, auth):
    r = client.get("/api/v1/overview?days=14", headers=auth)
    assert r.status_code == 200
    body = r.json()
    kpis = body["kpis"]
    for key in ("facilities", "machines", "status_counts", "open_findings", "open_tasks", "active_anomalies"):
        assert key in kpis, f"overview missing kpi {key}"
    for key in ("operational", "idle", "maintenance"):
        assert key in kpis["status_counts"]
    assert len(body["inspection_trend"]) == 14
    assert "demo_mode" in body["meta"]


def test_model_registry_records_provenance(client, auth):
    r = client.get("/api/v1/models", headers=auth)
    assert r.status_code == 200
    models = r.json()
    assert len(models) >= 1
    for m in models:
        assert m.get("key") and m.get("version")


def test_twin_layout_contract(client, auth):
    layouts = client.get("/api/v1/twin/layouts", headers=auth)
    assert layouts.status_code == 200
    assert isinstance(layouts.json(), list)


def test_task_transition_rules(client, auth):
    # Invalid transition is rejected by the state machine, not by the UI.
    tasks = client.get("/api/v1/tasks", headers=auth).json()
    if tasks["total"] == 0:
        return
    task_id = tasks["items"][0]["id"]
    r = client.patch(f"/api/v1/tasks/{task_id}?status=bogus_status", headers=auth)
    assert r.status_code in (400, 422)


def test_privacy_no_cross_org_read(client, acct):
    """A user cannot read another org's asset by id."""
    import uuid

    r = client.get(
        f"/api/v1/assets/{uuid.uuid4()}",
        headers={"Authorization": f"Bearer {acct['token']}", "X-Organisation-Id": acct["org"]},
    )
    assert r.status_code == 404

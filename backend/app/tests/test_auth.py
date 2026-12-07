"""Authentication, refresh-token rotation and session security."""
from __future__ import annotations

import uuid


def test_register_login_me(client, acct):
    r = client.post("/api/v1/auth/login", json={"email": acct["email"], "password": acct["password"]})
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"] and body["active_organisation_id"] == acct["org"]
    assert body["user"]["email"] == acct["email"]

    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert r.status_code == 200
    assert r.json()["email"] == acct["email"]


def test_bad_password_rejected(client, acct):
    r = client.post("/api/v1/auth/login", json={"email": acct["email"], "password": "wrong-password"})
    assert r.status_code == 401


def test_duplicate_email_rejected(client, acct):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": acct["email"], "password": "Another!Pass2026", "full_name": "Dup", "organisation_name": "Dup Org"},
    )
    assert r.status_code == 409


def test_unauthenticated_denied(client):
    assert client.get("/api/v1/assets").status_code == 401
    assert client.get("/api/v1/overview").status_code == 401


def test_refresh_rotation_and_reuse_detection(acct):
    """Isolated client: rotation works, replay is treated as theft."""
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    r = c.post("/api/v1/auth/login", json={"email": acct["email"], "password": acct["password"]})
    assert r.status_code == 200
    old_cookie = c.cookies.get("orbit_rt")
    assert old_cookie

    r = c.post("/api/v1/auth/refresh")
    assert r.status_code == 200, r.text
    new_cookie = c.cookies.get("orbit_rt")
    assert new_cookie and new_cookie != old_cookie

    # Replaying the consumed token must be treated as theft and revoke the family.
    replay = c.post("/api/v1/auth/refresh", headers={"Cookie": f"orbit_rt={old_cookie}"})
    assert replay.status_code == 401
    assert "reuse" in replay.json()["detail"].lower() or "revoked" in replay.json()["detail"].lower()


def test_forged_refresh_token_rejected(client, acct):
    forged = f"orbit_rt={acct['user_id']}.{'A' * 64}"
    r = client.post("/api/v1/auth/refresh", headers={"Cookie": forged})
    assert r.status_code == 401


def test_org_header_must_match_membership(client, acct):
    other = str(uuid.uuid4())
    r = client.get(
        "/api/v1/assets",
        headers={"Authorization": f"Bearer {acct['token']}", "X-Organisation-Id": other},
    )
    assert r.status_code in (403, 404), r.text

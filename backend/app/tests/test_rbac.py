"""Role-based access control is enforced on the backend, not just the UI.

Each role is created as a real membership in the throwaway test organisation,
logs in, and attempts an action outside its capability.
"""
from __future__ import annotations

import uuid

import pytest

ROLE_CASES = [
    # (role, action that must be FORBIDDEN)
    ("analyst", "POST /api/v1/tasks"),
    ("quality_inspector", "POST /api/v1/tasks"),
    ("maintenance_engineer", "PATCH /api/v1/admin/members/00000000-0000-0000-0000-000000000000"),
    ("plant_manager", "PATCH /api/v1/admin/members/00000000-0000-0000-0000-000000000000"),
    ("maintenance_engineer", "GET /api/v1/admin/audit-logs"),
]


def _add_member(acct, role: str) -> tuple[str, str]:
    """Owner invites a member with `role`; return (email, password)."""
    from app.core.security import hash_password
    from app.db.models import Membership, User
    from app.db.session import SessionLocal

    db = SessionLocal()
    email = f"pytest-{role}-{uuid.uuid4().hex[:8]}@orbit-pytest.example.com"
    pw = "Pytest!Pass2026"
    u = User(email=email, full_name=f"Pytest {role}", password_hash=hash_password(pw))
    db.add(u)
    db.flush()
    db.add(Membership(user_id=u.id, organisation_id=uuid.UUID(acct["org"]), role=role))
    db.commit()
    db.close()
    return email, pw


def _login(client, email: str, pw: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}", "X-Organisation-Id": body["active_organisation_id"]}


@pytest.mark.parametrize("role,forbidden", ROLE_CASES)
def test_role_cannot_perform_forbidden_action(client, acct, role, forbidden):
    email, pw = _add_member(acct, role)
    headers = _login(client, email, pw)
    method, path = forbidden.split(" ", 1)
    r = client.request(method, path, headers=headers, json={} if method == "POST" else None)
    assert r.status_code == 403, f"{role} should be forbidden {forbidden}, got {r.status_code}: {r.text}"


def test_owner_can_manage_org(client, acct, auth):
    assert client.get("/api/v1/admin/members", headers=auth).status_code == 200


def test_maintenance_engineer_can_create_task(client, acct):
    email, pw = _add_member(acct, "maintenance_engineer")
    headers = _login(client, email, pw)
    assets = client.get("/api/v1/assets", headers=headers).json()
    if assets["total"] == 0:
        pytest.skip("no assets in throwaway org")
    asset_id = assets["items"][0]["id"]
    r = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"asset_id": asset_id, "title": "RBAC test task", "priority": "medium"},
    )
    assert r.status_code in (200, 201), r.text

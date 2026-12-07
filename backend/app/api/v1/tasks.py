"""ORBIT Operations — maintenance task centre."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.db.models import (
    Anomaly,
    Asset,
    Inspection,
    MaintenanceComment,
    MaintenanceTask,
    Notification,
    User,
)
from app.schemas.common import ORMModel, Page
from app.services.crud import apply_sort, org_get, paginate

router = APIRouter(tags=["operations"])

ALLOWED_TRANSITIONS = {
    "open": {"acknowledged", "in_progress", "rejected", "closed"},
    "acknowledged": {"in_progress", "awaiting_parts", "resolved", "rejected"},
    "in_progress": {"awaiting_parts", "resolved", "rejected"},
    "awaiting_parts": {"in_progress", "resolved", "rejected"},
    "resolved": {"closed", "in_progress"},
    "rejected": set(),
    "closed": set(),
}


class TaskIn(BaseModel):
    asset_id: uuid.UUID
    title: str = Field(min_length=3, max_length=300)
    description: str | None = None
    priority: str = Field(default="medium", pattern="^(low|medium|high|critical)$")
    assignee_id: uuid.UUID | None = None
    due_date: datetime | None = None
    anomaly_id: uuid.UUID | None = None
    inspection_id: uuid.UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: str | None = Field(default=None, pattern="^(low|medium|high|critical)$")
    assignee_id: uuid.UUID | None = None
    due_date: datetime | None = None
    status: str | None = None
    resolution_notes: str | None = None
    rejection_reason: str | None = None


class TaskOut(ORMModel):
    id: uuid.UUID
    ref: str
    facility_id: uuid.UUID
    asset_id: uuid.UUID
    title: str
    description: str | None
    priority: str
    status: str
    assignee_id: uuid.UUID | None
    due_date: datetime | None
    resolution_notes: str | None
    created_at: datetime
    completed_at: datetime | None
    is_demo: bool
    anomaly_id: uuid.UUID | None
    inspection_id: uuid.UUID | None


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


def _next_ref(db, organisation_id: uuid.UUID) -> str:
    from sqlalchemy import func as sa_func

    n = db.scalar(select(sa_func.count()).select_from(MaintenanceTask).where(MaintenanceTask.organisation_id == organisation_id)) or 0
    return f"MT-{n + 1:05d}"


def _notify(db, org_id, user_id, kind, title, body, link):
    db.add(Notification(organisation_id=org_id, user_id=user_id, kind=kind, title=title, body=body, link=link))


@router.get("/tasks", response_model=Page[dict], summary="Maintenance tasks with filters")
def list_tasks(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    status: str | None = None,
    priority: str | None = None,
    asset_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
    overdue: bool = False,
    q: str | None = None,
    sort: str = "-created_at",
    page: int = 1,
    page_size: int = 25,
):
    stmt = select(MaintenanceTask).where(MaintenanceTask.organisation_id == p.organisation_id)
    if status == "active":
        stmt = stmt.where(MaintenanceTask.status.notin_(["resolved", "closed", "rejected"]))
    elif status:
        stmt = stmt.where(MaintenanceTask.status == status)
    if priority:
        stmt = stmt.where(MaintenanceTask.priority == priority)
    if asset_id:
        stmt = stmt.where(MaintenanceTask.asset_id == asset_id)
    if assignee_id:
        stmt = stmt.where(MaintenanceTask.assignee_id == assignee_id)
    if overdue:
        stmt = stmt.where(
            MaintenanceTask.due_date.isnot(None), MaintenanceTask.due_date < datetime.now(UTC),
            MaintenanceTask.status.notin_(["resolved", "closed", "rejected"]),
        )
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(MaintenanceTask.title.ilike(like), MaintenanceTask.ref.ilike(like)))
    stmt = apply_sort(stmt, MaintenanceTask, sort, MaintenanceTask.created_at.desc())
    rows, total = paginate(db, stmt, None, page, page_size)
    assets = {a.id: a for a in db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id)).all()}
    users = {u.id: u for u in db.scalars(select(User)).all()}
    now = datetime.now(UTC)
    items = []
    for t in rows:
        a = assets.get(t.asset_id)
        u = users.get(t.assignee_id) if t.assignee_id else None
        items.append({
            "id": str(t.id), "ref": t.ref, "title": t.title, "priority": t.priority, "status": t.status,
            "asset_id": str(t.asset_id), "asset_name": a.name if a else None, "asset_tag": a.asset_tag if a else None,
            "assignee": {"id": str(u.id), "name": u.full_name} if u else None,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "is_overdue": bool(t.due_date and t.due_date < now and t.status not in ("resolved", "closed", "rejected")),
            "created_at": t.created_at.isoformat(), "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            "is_demo": t.is_demo,
        })
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/tasks", status_code=201, summary="Create a maintenance task")
def create_task(body: TaskIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("task:write"))]):
    asset = org_get(db, Asset, p.organisation_id, body.asset_id)
    if asset is None:
        raise HTTPException(404, "Asset not found")
    if body.anomaly_id:
        an = org_get(db, Anomaly, p.organisation_id, body.anomaly_id)
        if an is None:
            raise HTTPException(404, "Source anomaly not found")
        an.status = "acknowledged"
        an.acknowledged_by = p.user.id
    if body.inspection_id:
        insp = org_get(db, Inspection, p.organisation_id, body.inspection_id)
        if insp is None:
            raise HTTPException(404, "Source inspection not found")
        insp.status = "confirmed"
    task = MaintenanceTask(
        organisation_id=p.organisation_id, ref=_next_ref(db, p.organisation_id),
        facility_id=asset.facility_id, asset_id=asset.id, title=body.title, description=body.description,
        priority=body.priority, status="open", assignee_id=body.assignee_id, due_date=body.due_date,
        anomaly_id=body.anomaly_id, inspection_id=body.inspection_id, created_by=p.user.id,
        is_demo=asset.is_demo,
    )
    db.add(task)
    db.flush()
    if body.assignee_id:
        _notify(db, p.organisation_id, body.assignee_id, "task_assigned", f"Task {task.ref} assigned to you", task.title, f"/maintenance/{task.id}")
    audit(db, p, "task.create", "maintenance_task", str(task.id), {"ref": task.ref, "priority": task.priority}, request)
    db.commit()
    return {"id": str(task.id), "ref": task.ref}


@router.get("/tasks/{task_id}", summary="Task detail with comments and audit trail")
def get_task(task_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    t = org_get(db, MaintenanceTask, p.organisation_id, task_id)
    if t is None:
        raise HTTPException(404, "Task not found")
    asset = db.get(Asset, t.asset_id)
    assignee = db.get(User, t.assignee_id) if t.assignee_id else None
    creator = db.get(User, t.created_by) if t.created_by else None
    comments = db.scalars(select(MaintenanceComment).where(MaintenanceComment.task_id == t.id).order_by(MaintenanceComment.created_at)).all()
    users = {u.id: u.full_name for u in db.scalars(select(User)).all()}
    from app.db.models import AuditLog

    logs = db.scalars(
        select(AuditLog).where(AuditLog.organisation_id == p.organisation_id, AuditLog.entity == "maintenance_task", AuditLog.entity_id == str(t.id)).order_by(AuditLog.created_at.desc())
    ).all()
    return {
        "id": str(t.id), "ref": t.ref, "title": t.title, "description": t.description, "priority": t.priority,
        "status": t.status, "due_date": t.due_date.isoformat() if t.due_date else None,
        "asset": {"id": str(asset.id), "name": asset.name, "asset_tag": asset.asset_tag} if asset else None,
        "assignee": {"id": str(assignee.id), "name": assignee.full_name} if assignee else None,
        "created_by": creator.full_name if creator else None,
        "created_at": t.created_at.isoformat(), "acknowledged_at": t.acknowledged_at.isoformat() if t.acknowledged_at else None,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "resolution_notes": t.resolution_notes, "rejection_reason": t.rejection_reason,
        "anomaly_id": str(t.anomaly_id) if t.anomaly_id else None,
        "inspection_id": str(t.inspection_id) if t.inspection_id else None,
        "allowed_transitions": sorted(ALLOWED_TRANSITIONS.get(t.status, set())),
        "comments": [{"id": str(c.id), "body": c.body, "author": users.get(c.author_id, "Unknown"), "at": c.created_at.isoformat()} for c in comments],
        "audit": [{"action": a.action, "at": a.created_at.isoformat(), "meta": a.meta} for a in logs],
        "is_demo": t.is_demo,
    }


@router.patch("/tasks/{task_id}", summary="Update task (assignment, priority, status workflow)")
def update_task(task_id: uuid.UUID, body: TaskUpdate, request: Request, db: DbSession,
                p: Annotated[Principal, Depends(require("task:write"))]):
    t = org_get(db, MaintenanceTask, p.organisation_id, task_id)
    if t is None:
        raise HTTPException(404, "Task not found")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] != t.status:
        new = data["status"]
        if new not in ALLOWED_TRANSITIONS.get(t.status, set()):
            raise HTTPException(422, f"Illegal transition {t.status} -> {new}")
        if new == "rejected" and not data.get("rejection_reason") and not t.rejection_reason:
            raise HTTPException(422, "A rejection reason is required")
        if new in ("resolved", "closed"):
            t.completed_at = datetime.now(UTC)
        if new == "acknowledged":
            t.acknowledged_at = datetime.now(UTC)
        _notify(db, p.organisation_id, t.assignee_id, "task_status",
                f"Task {t.ref} is now {new.replace('_', ' ')}", t.title, f"/maintenance/{t.id}")
    if "assignee_id" in data:
        if data["assignee_id"]:
            member = db.get(User, data["assignee_id"])
            if member is None:
                raise HTTPException(404, "Assignee not found")
            _notify(db, p.organisation_id, data["assignee_id"], "task_assigned", f"Task {t.ref} assigned to you", t.title, f"/maintenance/{t.id}")
    for k, v in data.items():
        setattr(t, k, v)
    audit(db, p, "task.update", "maintenance_task", str(t.id), {"fields": list(data.keys()), "status": t.status}, request)
    db.commit()
    return {"id": str(t.id), "status": t.status}


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_comment(task_id: uuid.UUID, body: CommentIn, db: DbSession, p: Annotated[Principal, Depends(require("task:write"))]):
    t = org_get(db, MaintenanceTask, p.organisation_id, task_id)
    if t is None:
        raise HTTPException(404, "Task not found")
    c = MaintenanceComment(organisation_id=p.organisation_id, task_id=t.id, author_id=p.user.id, body=body.body)
    db.add(c)
    db.commit()
    return {"id": str(c.id)}

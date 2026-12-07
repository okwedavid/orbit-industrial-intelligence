"""Administration: organisation, members, audit log, notifications, data sources."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.core.config import settings
from app.core.security import hash_password
from app.db.models import AuditLog, DataSource, Membership, Notification, Organisation, User
from app.services.crud import paginate

router = APIRouter(tags=["admin"])


class MemberIn(BaseModel):
    email: EmailStr
    full_name: str
    password: str = Field(min_length=10)
    role: str = Field(pattern="^(owner|admin|plant_manager|maintenance_engineer|quality_inspector|analyst)$")


class MemberOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    last_login_at: str | None


class OrgUpdate(BaseModel):
    name: str | None = None
    industry: str | None = None
    country: str | None = None


class SourceIn(BaseModel):
    name: str
    kind: str = Field(pattern="^(simulator|api|csv_import|manual)$")
    config: dict = Field(default_factory=dict)


@router.get("/admin/organisation", summary="Organisation profile and plan limits")
def get_org(db: DbSession, p: Annotated[Principal, Depends(require("org:read"))]):
    org = db.get(Organisation, p.organisation_id)
    members = db.scalars(select(Membership).where(Membership.organisation_id == p.organisation_id)).all()
    return {
        "id": str(org.id), "name": org.name, "slug": org.slug, "industry": org.industry, "country": org.country,
        "is_demo": org.is_demo, "members": len(members),
        "features": {
            "vision": True, "predict": True, "assistant": True,
            "assistant_provider": settings.llm_provider,
            "demo_mode": settings.demo_mode,
        },
    }


@router.patch("/admin/organisation")
def update_org(body: OrgUpdate, db: DbSession, p: Annotated[Principal, Depends(require("*"))] ):
    org = db.get(Organisation, p.organisation_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(org, k, v)
    db.commit()
    return {"detail": "Organisation updated"}


@router.get("/admin/members")
def list_members(db: DbSession, p: Annotated[Principal, Depends(require("admin:read"))]):
    rows = db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id).where(Membership.organisation_id == p.organisation_id)
    ).all()
    return [
        {"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": m.role,
         "is_active": u.is_active, "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}
        for m, u in rows
    ]


@router.post("/admin/members", status_code=201)
def invite_member(body: MemberIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("*"))]):
    if body.role in ("owner", "admin") and p.role not in ("owner", "admin"):
        raise HTTPException(403, "Only owners/admins can grant elevated roles")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None:
        user = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password))
        db.add(user)
        db.flush()
    elif db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.organisation_id == p.organisation_id)):
        raise HTTPException(409, "User is already a member of this organisation")
    db.add(Membership(user_id=user.id, organisation_id=p.organisation_id, role=body.role))
    audit(db, p, "member.invite", "user", str(user.id), {"role": body.role}, request)
    db.commit()
    return {"detail": "Member added", "id": str(user.id)}


@router.patch("/admin/members/{user_id}")
def change_role(user_id: uuid.UUID, role: str, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("*"))]):
    if role not in ("owner", "admin", "plant_manager", "maintenance_engineer", "quality_inspector", "analyst"):
        raise HTTPException(422, "Invalid role")
    m = db.scalar(select(Membership).where(Membership.user_id == user_id, Membership.organisation_id == p.organisation_id))
    if m is None:
        raise HTTPException(404, "Member not found")
    if m.role == "owner" and role != "owner":
        owners = db.scalar(select(Membership).where(Membership.organisation_id == p.organisation_id, Membership.role == "owner").with_only_columns(Membership.id).limit(2))
        if owners is None:
            raise HTTPException(422, "Cannot demote the last owner")
    m.role = role
    audit(db, p, "member.role_change", "user", str(user_id), {"role": role}, request)
    db.commit()
    return {"detail": "Role updated"}


@router.get("/admin/audit-logs", summary="Audit trail (org-scoped)")
def audit_logs(db: DbSession, p: Annotated[Principal, Depends(require("audit:read"))], action: str | None = None, page: int = 1, page_size: int = 50):
    stmt = select(AuditLog).where(AuditLog.organisation_id == p.organisation_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"{action}%"))
    stmt = stmt.order_by(AuditLog.created_at.desc())
    rows, total = paginate(db, stmt, None, page, page_size)
    users = {u.id: u.email for u in db.scalars(select(User)).all()}
    return {
        "items": [
            {"id": str(r.id), "action": r.action, "entity": r.entity, "entity_id": r.entity_id,
             "actor": users.get(r.actor_id, "system"), "meta": r.meta, "at": r.created_at.isoformat(), "ip": r.ip}
            for r in rows
        ],
        "total": total, "page": page, "page_size": page_size,
    }


@router.get("/notifications")
def notifications(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rows = db.scalars(
        select(Notification).where(
            Notification.organisation_id == p.organisation_id,
            (Notification.user_id == p.user.id) | (Notification.user_id.is_(None)),
        ).order_by(Notification.created_at.desc()).limit(40)
    ).all()
    return [
        {"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
         "read": n.read_at is not None, "at": n.created_at.isoformat()}
        for n in rows
    ]


@router.post("/notifications/read-all")
def read_all(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    from datetime import UTC, datetime

    rows = db.scalars(select(Notification).where(Notification.organisation_id == p.organisation_id, Notification.user_id == p.user.id, Notification.read_at.is_(None))).all()
    for n in rows:
        n.read_at = datetime.now(UTC)
    db.commit()
    return {"detail": f"{len(rows)} marked read"}


@router.get("/admin/data-sources")
def list_sources(db: DbSession, p: Annotated[Principal, Depends(require("org:read"))]):
    rows = db.scalars(select(DataSource).where(DataSource.organisation_id == p.organisation_id).order_by(DataSource.name)).all()
    return [{"id": str(s.id), "name": s.name, "kind": s.kind, "status": s.status,
             "last_seen_at": s.last_seen_at.isoformat() if s.last_seen_at else None} for s in rows]


@router.post("/admin/data-sources", status_code=201)
def create_source(body: SourceIn, db: DbSession, p: Annotated[Principal, Depends(require("*"))]):
    s = DataSource(organisation_id=p.organisation_id, name=body.name, kind=body.kind, config=body.config)
    db.add(s)
    db.commit()
    return {"id": str(s.id)}

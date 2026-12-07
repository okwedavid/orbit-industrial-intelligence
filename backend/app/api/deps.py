"""Shared FastAPI dependencies: authentication, tenancy, RBAC, audit."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

import jwt as pyjwt
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.models import AuditLog, Membership, User
from app.db.session import get_db

bearer = HTTPBearer(auto_error=False)

# Role capability matrix — enforced on the backend for every mutating route.
CAPABILITIES: dict[str, set[str]] = {
    "owner": {"*"},
    "admin": {"*"},
    "plant_manager": {
        "asset:write", "facility:write", "inspection:write", "inspection:review",
        "task:write", "task:assign", "telemetry:write", "document:write", "report:read", "twin:write",
        # plant managers run the plant: they may view the roster and the audit
        # trail, but not invite members or change roles (those need "*").
        "org:read", "audit:read", "admin:read",
    },
    "maintenance_engineer": {
        "asset:write", "inspection:write", "inspection:review", "task:write", "task:assign",
        "telemetry:write", "document:write", "twin:write",
        "org:read",
    },
    "quality_inspector": {"inspection:write", "inspection:review", "document:write", "asset:write", "org:read"},
    "analyst": {"org:read"},
}


@dataclass
class Principal:
    user: User
    membership: Membership
    organisation_id: uuid.UUID
    role: str

    def can(self, capability: str) -> bool:
        caps = CAPABILITIES.get(self.role, set())
        return "*" in caps or capability in caps


def _resolve_principal(
    creds: HTTPAuthorizationCredentials | None,
    x_org: str | None,
    db: Session,
) -> Principal:
    if creds is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = decode_token(creds.credentials)
    except pyjwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=401, detail="Session expired") from exc
    except pyjwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid session") from exc
    if payload.get("typ") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")

    user = db.get(User, uuid.UUID(payload["sub"])) if _is_uuid(payload.get("sub")) else None
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User inactive or missing")

    org_candidates = payload.get("orgs") or []
    org_id = x_org or payload.get("org")
    if org_id and org_id not in org_candidates:
        raise HTTPException(status_code=403, detail="Not a member of this organisation")
    if not org_id and org_candidates:
        org_id = org_candidates[0]
    if not org_id:
        raise HTTPException(status_code=403, detail="No organisation membership")

    membership = db.scalar(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.organisation_id == uuid.UUID(org_id),
        )
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Not a member of this organisation")
    return Principal(user=user, membership=membership, organisation_id=membership.organisation_id, role=membership.role)


def _is_uuid(v: str | None) -> bool:
    try:
        uuid.UUID(v or "")
        return True
    except ValueError:
        return False


def current_principal(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_organisation_id: Annotated[str | None, Header(alias="X-Organisation-Id")] = None,
    db: Session = Depends(get_db),
) -> Principal:
    p = _resolve_principal(creds, x_organisation_id, db)
    request.state.principal = p
    return p


def require(capability: str):
    def _checker(p: Annotated[Principal, Depends(current_principal)]) -> Principal:
        if not p.can(capability):
            raise HTTPException(status_code=403, detail=f"Missing permission: {capability}")
        return p

    return _checker


def audit(db: Session, p: Principal | None, action: str, entity: str, entity_id: str | None, meta: dict, request: Request | None = None) -> None:
    db.add(
        AuditLog(
            organisation_id=(p.organisation_id if p else meta.pop("organisation_id", None)),
            actor_id=p.user.id if p else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id else None,
            meta=meta or {},
            ip=(request.client.host if request and request.client else None),
        )
    )


DbSession = Annotated[Session, Depends(get_db)]
Ctx = Annotated[Principal, Depends(current_principal)]

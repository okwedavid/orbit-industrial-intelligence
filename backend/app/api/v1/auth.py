"""Registration, login, session refresh and profile."""
from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from app.api.deps import DbSession, audit, current_principal
from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh,
    verify_password,
)
from app.db.models import Membership, Organisation, RefreshToken, User
from app.schemas.common import ORMModel

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "orbit_rt"


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    organisation_name: str = Field(min_length=2, max_length=200)
    industry: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    organisations: list[dict]
    active_organisation_id: str
    user: dict


class MeOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    is_superadmin: bool


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]
    return s or f"org-{uuid.uuid4().hex[:6]}"


def _orgs_for(db, user_id: uuid.UUID) -> list[dict]:
    rows = db.scalars(
        select(Membership).where(Membership.user_id == user_id)
    ).all()
    return [{"id": str(m.organisation_id), "name": m.organisation.name, "role": m.role, "is_demo": m.organisation.is_demo} for m in rows]


def _issue_session(db, user: User, response: Response) -> TokenOut:
    orgs = _orgs_for(db, user.id)
    if not orgs:
        raise HTTPException(status_code=403, detail="This account has no organisation membership")
    active = orgs[0]["id"]
    token = create_access_token(str(user.id), active, orgs[0]["role"], {"orgs": [o["id"] for o in orgs]})
    raw_rt, rt_hash = create_refresh_token()
    user.last_login_at = datetime.now(UTC)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=rt_hash,
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    response.set_cookie(
        REFRESH_COOKIE,
        f"{user.id}.{raw_rt}",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.refresh_token_days * 86400,
        path="/api/v1/auth",
    )
    db.commit()
    return TokenOut(
        access_token=token,
        expires_in=settings.access_token_minutes * 60,
        organisations=orgs,
        active_organisation_id=active,
        user={"id": str(user.id), "email": user.email, "full_name": user.full_name},
    )


@router.post("/register", response_model=TokenOut, status_code=201, summary="Create an organisation and owner account")
def register(body: RegisterIn, request: Request, response: Response, db: DbSession):
    existing = db.scalar(select(User).where(User.email == body.email.lower()))
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    slug = _slugify(body.organisation_name)
    if db.scalar(select(Organisation).where(Organisation.slug == slug)):
        slug = f"{slug}-{uuid.uuid4().hex[:4]}"
    org = Organisation(name=body.organisation_name.strip(), slug=slug, industry=body.industry, is_demo=False)
    db.add(org)
    db.flush()
    user = User(email=body.email.lower(), full_name=body.full_name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    db.add(Membership(user_id=user.id, organisation_id=org.id, role="owner"))
    audit(db, None, "user.register", "organisation", str(org.id), {"email": user.email, "organisation_id": org.id}, request)
    db.commit()
    return _issue_session(db, user, response)


@router.post("/login", response_model=TokenOut, summary="Sign in")
def login(body: LoginIn, request: Request, response: Response, db: DbSession):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        # Uniform message to avoid user enumeration
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")
    return _issue_session(db, user, response)


@router.post("/refresh", response_model=TokenOut, summary="Rotate refresh cookie into a new access token")
def refresh(request: Request, response: Response, db: DbSession):
    raw = request.cookies.get(REFRESH_COOKIE, "")
    if "." not in raw:
        raise HTTPException(status_code=401, detail="No refresh session")
    uid, token = raw.split(".", 1)
    try:
        user_uuid = uuid.UUID(uid)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid refresh session") from exc
    user = db.get(User, user_uuid)
    if user is None or not user.is_active or len(token) < 20:
        raise HTTPException(status_code=401, detail="Invalid refresh session")

    now = datetime.now(UTC)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh(token)))
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=401, detail="Invalid refresh session")
    if row.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Refresh session revoked")
    if row.used_at is not None:
        # Token reuse = likely theft: revoke every session for this user.
        for sibling in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))):
            sibling.revoked_at = now
        db.commit()
        response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
        raise HTTPException(status_code=401, detail="Refresh session reuse detected; all sessions revoked")
    if row.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh session expired")

    row.used_at = now  # rotate: this token is single-use
    db.flush()
    return _issue_session(db, user, response)


@router.post("/logout", summary="Clear refresh cookie and revoke the session")
def logout(request: Request, response: Response, db: DbSession):
    raw = request.cookies.get(REFRESH_COOKIE, "")
    if "." in raw:
        _uid, token = raw.split(".", 1)
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh(token)))
        if row is not None and row.revoked_at is None:
            row.revoked_at = datetime.now(UTC)
            db.commit()
    response.delete_cookie(REFRESH_COOKIE, path="/api/v1/auth")
    return {"detail": "Signed out"}


@router.get("/me", summary="Current user and memberships")
def me(db: DbSession, p: Annotated = Depends(current_principal)):
    return {
        "id": str(p.user.id),
        "email": p.user.email,
        "full_name": p.user.full_name,
        "role": p.role,
        "organisation_id": str(p.organisation_id),
        "organisations": _orgs_for(db, p.user.id),
    }

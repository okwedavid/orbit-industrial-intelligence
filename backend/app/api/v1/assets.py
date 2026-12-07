"""Facilities, production lines, asset categories and the asset registry."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.db.models import (
    ASSET_STATUSES,
    Anomaly,
    Asset,
    AssetCategory,
    Facility,
    Inspection,
    MaintenanceTask,
    ProductionLine,
    SensorDefinition,
)
from app.schemas.common import ORMModel, Page
from app.services.crud import apply_sort, org_get, paginate

router = APIRouter(tags=["assets"])


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------
class FacilityIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=1, max_length=60)
    address: str | None = None
    timezone: str = "Africa/Lagos"


class FacilityOut(ORMModel):
    id: uuid.UUID
    name: str
    code: str
    address: str | None
    timezone: str
    is_demo: bool


class LineIn(BaseModel):
    facility_id: uuid.UUID
    name: str
    code: str
    description: str | None = None


class LineOut(ORMModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    name: str
    code: str
    description: str | None


class CategoryIn(BaseModel):
    name: str
    description: str | None = None


class CategoryOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None


class AssetIn(BaseModel):
    facility_id: uuid.UUID
    production_line_id: uuid.UUID | None = None
    name: str = Field(min_length=2, max_length=200)
    asset_tag: str = Field(min_length=1, max_length=80)
    manufacturer: str | None = None
    model: str | None = None
    serial_number: str | None = None
    category: str | None = None
    installed_on: datetime | None = None
    status: str = "operational"
    location: str | None = None
    description: str | None = None
    specs: dict = Field(default_factory=dict)
    maintenance_interval_days: int | None = None
    kind: Literal["machine", "component"] = "machine"
    parent_id: uuid.UUID | None = None


class AssetUpdate(BaseModel):
    name: str | None = None
    production_line_id: uuid.UUID | None = None
    manufacturer: str | None = None
    model: str | None = None
    serial_number: str | None = None
    category: str | None = None
    installed_on: datetime | None = None
    status: str | None = None
    location: str | None = None
    description: str | None = None
    specs: dict | None = None
    maintenance_interval_days: int | None = None


class AssetOut(ORMModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    production_line_id: uuid.UUID | None
    name: str
    asset_tag: str
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    category: str | None
    status: str
    location: str | None
    description: str | None
    specs: dict
    installed_on: datetime | None
    maintenance_interval_days: int | None
    last_maintenance_on: datetime | None
    kind: str
    is_demo: bool
    created_at: datetime


class AssetDetail(AssetOut):
    line_name: str | None = None
    facility_name: str | None = None
    sensors: list[dict] = Field(default_factory=list)
    open_anomalies: int = 0
    open_tasks: int = 0
    latest_inspection: dict | None = None


# --------------------------------------------------------------------------
# Facilities
# --------------------------------------------------------------------------
@router.get("/facilities", response_model=Page[FacilityOut], summary="List facilities")
def list_facilities(db: DbSession, p: Annotated[Principal, Depends(current_principal)], page: int = 1, page_size: int = 50):
    stmt = select(Facility).where(Facility.organisation_id == p.organisation_id)
    rows, total = paginate(db, stmt, Facility.name, page, page_size)
    return Page(items=[FacilityOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.post("/facilities", response_model=FacilityOut, status_code=201)
def create_facility(body: FacilityIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("facility:write"))]):
    f = Facility(organisation_id=p.organisation_id, **body.model_dump())
    db.add(f)
    audit(db, p, "facility.create", "facility", None, {"name": body.name}, request)
    db.commit()
    return FacilityOut.model_validate(f)


@router.get("/production-lines", response_model=Page[LineOut], summary="List production lines")
def list_lines(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    facility_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 100,
):
    stmt = select(ProductionLine).where(ProductionLine.organisation_id == p.organisation_id)
    if facility_id:
        stmt = stmt.where(ProductionLine.facility_id == facility_id)
    rows, total = paginate(db, stmt, ProductionLine.name, page, page_size)
    return Page(items=[LineOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.post("/production-lines", response_model=LineOut, status_code=201)
def create_line(body: LineIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("facility:write"))]):
    if not org_get(db, Facility, p.organisation_id, body.facility_id):
        raise HTTPException(404, "Facility not found")
    ln = ProductionLine(organisation_id=p.organisation_id, **body.model_dump())
    db.add(ln)
    audit(db, p, "production_line.create", "production_line", None, {"name": body.name}, request)
    db.commit()
    return LineOut.model_validate(ln)


@router.get("/asset-categories", response_model=list[CategoryOut])
def list_categories(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rows = db.scalars(select(AssetCategory).where(AssetCategory.organisation_id == p.organisation_id).order_by(AssetCategory.name)).all()
    return [CategoryOut.model_validate(r) for r in rows]


@router.post("/asset-categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, db: DbSession, p: Annotated[Principal, Depends(require("asset:write"))]):
    c = AssetCategory(organisation_id=p.organisation_id, name=body.name, description=body.description)
    db.add(c)
    db.commit()
    return CategoryOut.model_validate(c)


# --------------------------------------------------------------------------
# Assets
# --------------------------------------------------------------------------
@router.get("/assets", response_model=Page[AssetOut], summary="List / filter assets")
def list_assets(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    q: str | None = None,
    facility_id: uuid.UUID | None = None,
    production_line_id: uuid.UUID | None = None,
    status: str | None = None,
    category: str | None = None,
    sort: str = "name",
    page: int = 1,
    page_size: int = 50,
):
    stmt = select(Asset).where(Asset.organisation_id == p.organisation_id, Asset.kind == "machine")
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Asset.name.ilike(like), Asset.asset_tag.ilike(like), Asset.serial_number.ilike(like), Asset.manufacturer.ilike(like)))
    if facility_id:
        stmt = stmt.where(Asset.facility_id == facility_id)
    if production_line_id:
        stmt = stmt.where(Asset.production_line_id == production_line_id)
    if status:
        stmt = stmt.where(Asset.status == status)
    if category:
        stmt = stmt.where(Asset.category == category)
    stmt = apply_sort(stmt, Asset, sort, Asset.name)
    rows, total = paginate(db, stmt, None, page, page_size)
    return Page(items=[AssetOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


def _get_asset(db, p, asset_id) -> Asset:
    a = org_get(db, Asset, p.organisation_id, asset_id)
    if a is None:
        raise HTTPException(404, "Asset not found")
    return a


@router.post("/assets", response_model=AssetOut, status_code=201)
def create_asset(body: AssetIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("asset:write"))]):
    if body.status not in ASSET_STATUSES:
        raise HTTPException(422, f"status must be one of {ASSET_STATUSES}")
    if not org_get(db, Facility, p.organisation_id, body.facility_id):
        raise HTTPException(404, "Facility not found")
    if body.production_line_id and not org_get(db, ProductionLine, p.organisation_id, body.production_line_id):
        raise HTTPException(404, "Production line not found")
    a = Asset(organisation_id=p.organisation_id, **body.model_dump())
    db.add(a)
    db.flush()
    audit(db, p, "asset.create", "asset", str(a.id), {"name": a.name, "tag": a.asset_tag}, request)
    db.commit()
    return AssetOut.model_validate(a)


@router.get("/assets/{asset_id}", response_model=AssetDetail, summary="Asset detail with sensors and workload")
def get_asset(asset_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    a = _get_asset(db, p, asset_id)
    sensors = db.scalars(select(SensorDefinition).where(SensorDefinition.asset_id == a.id).order_by(SensorDefinition.name)).all()

    open_anoms = db.scalar(
        select(func.count()).select_from(Anomaly).where(Anomaly.asset_id == a.id, Anomaly.status == "open")
    )
    open_tasks = db.scalar(
        select(func.count()).select_from(MaintenanceTask).where(
            MaintenanceTask.asset_id == a.id, MaintenanceTask.status.notin_(["resolved", "closed", "rejected"])
        )
    )
    latest = db.scalar(select(Inspection).where(Inspection.asset_id == a.id).order_by(Inspection.created_at.desc()).limit(1))
    # Validate only scalar columns; `sensors` is populated explicitly below
    # (the ORM relationship holds SensorDefinition rows, not dicts).
    payload = {c.name: getattr(a, c.name) for c in a.__table__.columns if c.name != "sensors"}
    payload["sensors"] = []
    detail = AssetDetail(**payload)
    detail.line_name = a.production_line.name if a.production_line else None
    detail.facility_name = a.facility.name if a.facility else None
    detail.sensors = [
        {"id": str(s.id), "name": s.name, "channel": s.channel, "unit": s.unit, "is_demo": s.is_demo} for s in sensors
    ]
    detail.open_anomalies = int(open_anoms or 0)
    detail.open_tasks = int(open_tasks or 0)
    if latest:
        detail.latest_inspection = {
            "id": str(latest.id),
            "decision": latest.decision,
            "top_label": latest.top_label,
            "created_at": latest.created_at.isoformat(),
        }
    return detail


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: uuid.UUID, body: AssetUpdate, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("asset:write"))]):
    a = _get_asset(db, p, asset_id)
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in ASSET_STATUSES:
        raise HTTPException(422, f"status must be one of {ASSET_STATUSES}")
    for k, v in data.items():
        setattr(a, k, v)
    audit(db, p, "asset.update", "asset", str(a.id), {"fields": list(data.keys())}, request)
    db.commit()
    return AssetOut.model_validate(a)


@router.delete("/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: uuid.UUID, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("asset:write"))]):
    a = _get_asset(db, p, asset_id)
    db.delete(a)
    audit(db, p, "asset.delete", "asset", str(a.id), {"name": a.name}, request)
    db.commit()


# --------------------------------------------------------------------------
# CSV import / export
# --------------------------------------------------------------------------
CSV_FIELDS = ["asset_tag", "name", "facility_code", "line_code", "category", "manufacturer", "model", "serial_number", "status", "location", "maintenance_interval_days"]


@router.get("/assets/export/csv", summary="Export asset registry as CSV")
def export_assets_csv(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rows = db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id, Asset.kind == "machine").order_by(Asset.name)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_FIELDS + ["id"])
    for a in rows:
        w.writerow([
            a.asset_tag, a.name, a.facility.code if a.facility else "", a.production_line.code if a.production_line else "",
            a.category or "", a.manufacturer or "", a.model or "", a.serial_number or "", a.status, a.location or "",
            a.maintenance_interval_days or "", str(a.id),
        ])
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="orbit-assets.csv"'},
    )


@router.post("/assets/import/csv", summary="Import assets from CSV (validated, partial-success reporting)")
def import_assets_csv(
    request: Request,
    db: DbSession,
    p: Annotated[Principal, Depends(require("asset:write"))],
    file: Annotated[UploadFile, File()],
):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(422, "Expected a .csv file")
    raw = file.file.read()
    if len(raw) > 2_000_000:
        raise HTTPException(413, "CSV too large (max 2 MB)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text))
    required = {"asset_tag", "name", "facility_code"}
    missing = required - set(reader.fieldnames or [])
    if missing:
        raise HTTPException(422, f"Missing required columns: {sorted(missing)}")

    facilities = {f.code: f for f in db.scalars(select(Facility).where(Facility.organisation_id == p.organisation_id)).all()}
    lines = {ln.code: ln for ln in db.scalars(select(ProductionLine).where(ProductionLine.organisation_id == p.organisation_id)).all()}
    existing_tags = {a.asset_tag for a in db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id)).all()}

    created, errors = 0, []
    for i, row in enumerate(reader, start=2):
        tag = (row.get("asset_tag") or "").strip()
        name = (row.get("name") or "").strip()
        fac = facilities.get((row.get("facility_code") or "").strip())
        if not tag or not name:
            errors.append({"row": i, "error": "asset_tag and name are required"})
            continue
        if fac is None:
            errors.append({"row": i, "error": f"unknown facility_code '{row.get('facility_code')}'"})
            continue
        if tag in existing_tags:
            errors.append({"row": i, "error": f"duplicate asset_tag '{tag}'"})
            continue
        status = (row.get("status") or "operational").strip()
        if status not in ASSET_STATUSES:
            errors.append({"row": i, "error": f"invalid status '{status}'"})
            continue
        try:
            interval = int(row["maintenance_interval_days"]) if row.get("maintenance_interval_days") else None
        except ValueError:
            errors.append({"row": i, "error": "maintenance_interval_days must be an integer"})
            continue
        line = lines.get((row.get("line_code") or "").strip()) if row.get("line_code") else None
        db.add(Asset(
            organisation_id=p.organisation_id, facility_id=fac.id, production_line_id=line.id if line else None,
            name=name, asset_tag=tag, category=(row.get("category") or None), manufacturer=(row.get("manufacturer") or None),
            model=(row.get("model") or None), serial_number=(row.get("serial_number") or None), status=status,
            location=(row.get("location") or None), maintenance_interval_days=interval,
        ))
        existing_tags.add(tag)
        created += 1
    audit(db, p, "asset.import_csv", "asset", None, {"created": created, "rejected": len(errors)}, request)
    db.commit()
    return {"created": created, "rejected": len(errors), "errors": errors[:100], "error_total": len(errors)}

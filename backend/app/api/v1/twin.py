"""ORBIT Twin API — layout CRUD and live asset state overlay."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.db.models import (
    Anomaly,
    Asset,
    DigitalTwinLayout,
    DigitalTwinObject,
    Facility,
    Inspection,
    MaintenanceTask,
    ProductionLine,
)
from app.services.crud import org_get

router = APIRouter(tags=["twin"])


class ObjectIn(BaseModel):
    asset_id: uuid.UUID
    x: float = 0
    z: float = 0
    rotation_y: float = 0
    width: float = Field(default=2, gt=0.2, le=30)
    height: float = Field(default=1.5, gt=0.1, le=15)
    depth: float = Field(default=1.5, gt=0.2, le=30)
    shape: str = Field(default="box", pattern="^(box|cylinder|machine)$")


class LayoutIn(BaseModel):
    facility_id: uuid.UUID
    name: str
    width_m: float = 60
    depth_m: float = 40
    objects: list[ObjectIn] = Field(default_factory=list)


@router.get("/twin/layouts", summary="Digital twin layouts for a facility")
def list_layouts(db: DbSession, p: Annotated[Principal, Depends(current_principal)], facility_id: uuid.UUID | None = None):
    stmt = select(DigitalTwinLayout).where(DigitalTwinLayout.organisation_id == p.organisation_id)
    if facility_id:
        stmt = stmt.where(DigitalTwinLayout.facility_id == facility_id)
    rows = db.scalars(stmt.order_by(DigitalTwinLayout.created_at)).all()
    return [{"id": str(r.id), "facility_id": str(r.facility_id), "name": r.name, "width_m": r.width_m, "depth_m": r.depth_m, "is_default": r.is_default} for r in rows]


@router.get("/twin/layouts/{layout_id}", summary="Layout with objects + live asset state")
def get_layout(layout_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    layout = db.scalar(select(DigitalTwinLayout).where(DigitalTwinLayout.id == layout_id, DigitalTwinLayout.organisation_id == p.organisation_id))
    if layout is None:
        raise HTTPException(404, "Layout not found")
    objects = db.scalars(select(DigitalTwinObject).where(DigitalTwinObject.layout_id == layout.id)).all()
    assets = {a.id: a for a in db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id)).all()}
    open_anomalies: dict[uuid.UUID, list] = {}
    for an in db.scalars(select(Anomaly).where(Anomaly.organisation_id == p.organisation_id, Anomaly.status == "open")).all():
        open_anomalies.setdefault(an.asset_id, []).append(an)
    open_tasks: dict[uuid.UUID, int] = {}
    for t in db.scalars(select(MaintenanceTask).where(MaintenanceTask.organisation_id == p.organisation_id, MaintenanceTask.status.notin_(["resolved", "closed", "rejected"]))).all():
        open_tasks[t.asset_id] = open_tasks.get(t.asset_id, 0) + 1
    last_insp = {}
    for insp in db.scalars(select(Inspection).where(Inspection.organisation_id == p.organisation_id).order_by(Inspection.created_at)).all():
        last_insp[insp.asset_id] = insp
    lines = {ln.id: ln.name for ln in db.scalars(select(ProductionLine).where(ProductionLine.organisation_id == p.organisation_id)).all()}

    out_objects = []
    for o in objects:
        a = assets.get(o.asset_id)
        if a is None:
            continue
        anoms = open_anomalies.get(a.id, [])
        worst = max((x.severity for x in anoms), key=lambda s: {"low": 1, "medium": 2, "high": 3, "critical": 4}.get(s, 0), default=None)
        insp = last_insp.get(a.id)
        out_objects.append({
            "id": str(o.id), "asset_id": str(a.id), "asset_tag": a.asset_tag, "name": a.name,
            "category": a.category, "line_id": str(a.production_line_id) if a.production_line_id else None,
            "line_name": lines.get(a.production_line_id) if a.production_line_id else None,
            "status": a.status,
            "x": o.x, "z": o.z, "rotation_y": o.rotation_y, "width": o.width, "height": o.height, "depth": o.depth, "shape": o.shape,
            "open_anomalies": len(anoms), "worst_severity": worst, "open_tasks": open_tasks.get(a.id, 0),
            "last_inspection": {"decision": insp.decision, "label": insp.top_label, "at": insp.created_at.isoformat()} if insp else None,
            "is_demo": a.is_demo,
        })
    facility = db.get(Facility, layout.facility_id)
    return {
        "id": str(layout.id), "name": layout.name, "width_m": layout.width_m, "depth_m": layout.depth_m,
        "facility": {"id": str(facility.id), "name": facility.name, "is_demo": facility.is_demo} if facility else None,
        "objects": out_objects,
    }


@router.post("/twin/layouts", status_code=201)
def create_layout(body: LayoutIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(require("twin:write"))]):
    if not org_get(db, Facility, p.organisation_id, body.facility_id):
        raise HTTPException(404, "Facility not found")
    asset_ids = {a.id for a in db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id)).all()}
    for o in body.objects:
        if o.asset_id not in asset_ids:
            raise HTTPException(422, f"Asset {o.asset_id} does not belong to this organisation")
    layout = DigitalTwinLayout(
        organisation_id=p.organisation_id, facility_id=body.facility_id, name=body.name,
        width_m=body.width_m, depth_m=body.depth_m, is_default=not db.scalar(select(DigitalTwinLayout.id).where(DigitalTwinLayout.organisation_id == p.organisation_id)) is not None,
    )
    db.add(layout)
    db.flush()
    for o in body.objects:
        db.add(DigitalTwinObject(organisation_id=p.organisation_id, layout_id=layout.id, **o.model_dump()))
    audit(db, p, "twin.layout_create", "digital_twin_layout", str(layout.id), {"name": body.name, "objects": len(body.objects)}, request)
    db.commit()
    return {"id": str(layout.id)}


@router.put("/twin/layouts/{layout_id}/objects", summary="Replace layout placement (editor save)")
def replace_objects(layout_id: uuid.UUID, objects: list[ObjectIn], request: Request, db: DbSession,
                    p: Annotated[Principal, Depends(require("twin:write"))]):
    layout = db.scalar(select(DigitalTwinLayout).where(DigitalTwinLayout.id == layout_id, DigitalTwinLayout.organisation_id == p.organisation_id))
    if layout is None:
        raise HTTPException(404, "Layout not found")
    asset_ids = {a.id for a in db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id)).all()}
    for o in objects:
        if o.asset_id not in asset_ids:
            raise HTTPException(422, "Asset not in organisation")
    for existing in db.scalars(select(DigitalTwinObject).where(DigitalTwinObject.layout_id == layout.id)).all():
        db.delete(existing)
    db.flush()
    for o in objects:
        db.add(DigitalTwinObject(organisation_id=p.organisation_id, layout_id=layout.id, **o.model_dump()))
    audit(db, p, "twin.layout_update", "digital_twin_layout", str(layout.id), {"objects": len(objects)}, request)
    db.commit()
    return {"detail": "Layout saved", "objects": len(objects)}

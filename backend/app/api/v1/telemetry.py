"""Telemetry ingestion and analytics API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.db.models import (
    Anomaly,
    Asset,
    SensorDefinition,
    SensorReading,
    TelemetryBatch,
)
from app.schemas.common import ORMModel, Page
from app.services import telemetry as telemetry_service
from app.services.crud import org_get, paginate

router = APIRouter(tags=["telemetry"])


class SensorIn(BaseModel):
    asset_id: uuid.UUID
    name: str
    channel: str = Field(pattern="^(vibration|temperature|pressure|current|speed|runtime|state|other)$")
    unit: str
    sampling_interval_s: int | None = None
    min_value: float | None = None
    max_value: float | None = None


class SensorOut(ORMModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    name: str
    channel: str
    unit: str
    sampling_interval_s: int | None
    min_value: float | None
    max_value: float | None
    is_demo: bool


class BatchOut(ORMModel):
    id: uuid.UUID
    kind: str
    filename: str | None
    status: str
    rows_total: int
    rows_accepted: int
    rows_rejected: int
    quality_report: dict
    error_report: list
    is_simulated: bool
    created_at: datetime
    completed_at: datetime | None


@router.get("/sensors", response_model=list[SensorOut])
def list_sensors(db: DbSession, p: Annotated[Principal, Depends(current_principal)], asset_id: uuid.UUID | None = None):
    stmt = select(SensorDefinition).where(SensorDefinition.organisation_id == p.organisation_id)
    if asset_id:
        stmt = stmt.where(SensorDefinition.asset_id == asset_id)
    return [SensorOut.model_validate(s) for s in db.scalars(stmt.order_by(SensorDefinition.name)).all()]


@router.post("/sensors", response_model=SensorOut, status_code=201)
def create_sensor(body: SensorIn, db: DbSession, p: Annotated[Principal, Depends(require("telemetry:write"))]):
    if not org_get(db, Asset, p.organisation_id, body.asset_id):
        raise HTTPException(404, "Asset not found")
    s = SensorDefinition(organisation_id=p.organisation_id, is_demo=False, **body.model_dump())
    db.add(s)
    db.commit()
    return SensorOut.model_validate(s)


@router.get("/telemetry/batches", response_model=Page[BatchOut], summary="Ingestion batch history with data-quality reports")
def list_batches(db: DbSession, p: Annotated[Principal, Depends(current_principal)], page: int = 1, page_size: int = 20):
    stmt = select(TelemetryBatch).where(TelemetryBatch.organisation_id == p.organisation_id).order_by(TelemetryBatch.created_at.desc())
    rows, total = paginate(db, stmt, None, page, page_size)
    return Page(items=[BatchOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.post("/telemetry/import/csv", response_model=BatchOut, summary="Validated CSV telemetry ingestion")
def import_telemetry_csv(
    request: Request,
    db: DbSession,
    p: Annotated[Principal, Depends(require("telemetry:write"))],
    file: Annotated[UploadFile, File()],
    data_source_id: Annotated[uuid.UUID | None, Form()] = None,
):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(422, "Expected a .csv file")
    content = file.file.read()
    if len(content) > 20_000_000:
        raise HTTPException(413, "CSV too large (max 20 MB per batch)")
    batch = telemetry_service.ingest_csv(
        db, p.organisation_id, content, file.filename or "upload.csv", data_source_id,
    )
    audit(db, p, "telemetry.import_csv", "telemetry_batch", str(batch.id),
          {"accepted": batch.rows_accepted, "rejected": batch.rows_rejected}, request)
    db.commit()
    return BatchOut.model_validate(batch)


@router.get("/telemetry/series", summary="Historical series for an asset (chart data)")
def get_series(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    asset_id: uuid.UUID,
    hours: int = Query(default=72, ge=1, le=24 * 365),
):
    if not org_get(db, Asset, p.organisation_id, asset_id):
        raise HTTPException(404, "Asset not found")
    series = telemetry_service.sensor_window(db, asset_id, hours)
    return {"asset_id": str(asset_id), "hours": hours, "series": series}


@router.get("/telemetry/latest", summary="Latest reading per sensor for assets in a facility")
def latest_readings(db: DbSession, p: Annotated[Principal, Depends(current_principal)], facility_id: uuid.UUID | None = None):
    q = (
        select(
            SensorDefinition.id, SensorDefinition.channel, SensorDefinition.unit, SensorDefinition.asset_id,
            func.max(SensorReading.ts).label("last_ts"),
        )
        .join(SensorReading, SensorReading.sensor_id == SensorDefinition.id)
        .where(SensorReading.organisation_id == p.organisation_id)
        .group_by(SensorDefinition.id, SensorDefinition.channel, SensorDefinition.unit, SensorDefinition.asset_id)
    )
    rows = db.execute(q).all()
    return [
        {"sensor_id": str(r[0]), "channel": r[1], "unit": r[2], "asset_id": str(r[3]), "last_ts": r[4].isoformat()}
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Anomalies
# ---------------------------------------------------------------------------
@router.post("/telemetry/anomalies/scan", summary="Run anomaly detection for an asset (or all assets)")
def scan_anomalies(
    db: DbSession,
    p: Annotated[Principal, Depends(require("telemetry:write"))],
    asset_id: uuid.UUID | None = None,
    hours: int = 240,
):
    assets = (
        [org_get(db, Asset, p.organisation_id, asset_id)] if asset_id
        else db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id).order_by(Asset.name)).all()
    )
    if asset_id and assets[0] is None:
        raise HTTPException(404, "Asset not found")
    results = []
    for a in [x for x in assets if x is not None]:
        results.extend(telemetry_service.run_anomaly_detection(db, a.id, hours=hours))
    return {"anomalies": results, "count": len(results)}


@router.get("/anomalies", response_model=Page[dict], summary="Anomaly history")
def list_anomalies(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    asset_id: uuid.UUID | None = None,
    status: str | None = "open",
    severity: str | None = None,
    page: int = 1,
    page_size: int = 25,
):
    stmt = select(Anomaly).where(Anomaly.organisation_id == p.organisation_id)
    if asset_id:
        stmt = stmt.where(Anomaly.asset_id == asset_id)
    if status:
        stmt = stmt.where(Anomaly.status == status)
    if severity:
        stmt = stmt.where(Anomaly.severity == severity)
    stmt = stmt.order_by(Anomaly.detected_at.desc())
    rows, total = paginate(db, stmt, None, page, page_size)
    assets = {a.id: a for a in db.scalars(select(Asset).where(Asset.organisation_id == p.organisation_id)).all()}
    items = []
    for a in rows:
        asset = assets.get(a.asset_id)
        items.append({
            "id": str(a.id), "asset_id": str(a.asset_id), "asset_name": asset.name if asset else None,
            "asset_tag": asset.asset_tag if asset else None, "detected_at": a.detected_at.isoformat(),
            "window": [a.window_start.isoformat() if a.window_start else None, a.window_end.isoformat() if a.window_end else None],
            "score": a.score, "severity": a.severity, "status": a.status, "contributors": a.contributors,
            "observed_value": a.observed_value, "expected_range": a.expected_range,
            "model": f"{a.model_key}@{a.model_version}", "data_quality": a.data_quality,
            "recommended_action": a.recommended_action, "limitations": a.limitations,
            "is_simulated_data": a.is_simulated_data,
        })
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.patch("/anomalies/{anomaly_id}", summary="Acknowledge / resolve / dismiss an anomaly")
def update_anomaly(anomaly_id: uuid.UUID, status: str, request: Request, db: DbSession,
                   p: Annotated[Principal, Depends(require("telemetry:write"))]):
    if status not in ("open", "acknowledged", "resolved", "dismissed"):
        raise HTTPException(422, "Invalid status")
    a = org_get(db, Anomaly, p.organisation_id, anomaly_id)
    if a is None:
        raise HTTPException(404, "Anomaly not found")
    a.status = status
    if status in ("acknowledged", "resolved", "dismissed"):
        a.acknowledged_by = p.user.id
    audit(db, p, f"anomaly.{status}", "anomaly", str(a.id), {}, request)
    db.commit()
    return {"detail": f"Anomaly {status}", "id": str(a.id)}

"""ORBIT Vision API — upload, inspect, review, export."""
from __future__ import annotations

import csv
import io
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.db.models import (
    Asset,
    Inspection,
    InspectionImage,
    InspectionPrediction,
    InspectionProfile,
    InspectionReview,
    ModelRegistry,
)
from app.schemas.common import ORMModel, Page
from app.services import vision as vision_service
from app.services.crud import apply_sort, org_get, paginate

router = APIRouter(tags=["vision"])


class ProfileIn(BaseModel):
    name: str
    description: str | None = None
    model_key: str = "msdd-cls-v1"
    supported_categories: list[str] = Field(default_factory=list)
    thresholds: dict = Field(default_factory=dict)


class ProfileOut(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    model_key: str
    supported_categories: list[str]
    thresholds: dict
    is_active: bool
    is_demo: bool


class ReviewIn(BaseModel):
    verdict: str = Field(pattern="^(confirmed|rejected|rework)$")
    corrected_label: str | None = None
    notes: str | None = None


class ModelOut(ORMModel):
    id: uuid.UUID
    key: str
    version: str
    task: str
    framework: str
    metrics: dict
    provenance: dict
    limitations: str | None
    status: str


@router.get("/models", response_model=list[ModelOut], summary="Registered models with provenance and metrics")
def list_models(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rows = db.scalars(
        select(ModelRegistry).where(
            (ModelRegistry.organisation_id.is_(None)) | (ModelRegistry.organisation_id == p.organisation_id)
        ).order_by(ModelRegistry.task, ModelRegistry.key)
    ).all()
    return [ModelOut.model_validate(r) for r in rows]


@router.get("/inspection-profiles", response_model=list[ProfileOut])
def list_profiles(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rows = db.scalars(
        select(InspectionProfile).where(InspectionProfile.organisation_id == p.organisation_id, InspectionProfile.is_active).order_by(InspectionProfile.name)
    ).all()
    return [ProfileOut.model_validate(r) for r in rows]


@router.post("/inspection-profiles", response_model=ProfileOut, status_code=201)
def create_profile(body: ProfileIn, db: DbSession, p: Annotated[Principal, Depends(require("inspection:write"))]):
    prof = InspectionProfile(organisation_id=p.organisation_id, **body.model_dump())
    db.add(prof)
    db.commit()
    return ProfileOut.model_validate(prof)


def _inspection_payload(insp: Inspection, db) -> dict:
    img = db.get(InspectionImage, insp.image_id)
    asset = db.get(Asset, insp.asset_id)
    preds = db.scalars(select(InspectionPrediction).where(InspectionPrediction.inspection_id == insp.id)).all()
    reviews = db.scalars(select(InspectionReview).where(InspectionReview.inspection_id == insp.id).order_by(InspectionReview.created_at.desc())).all()
    return {
        "id": str(insp.id),
        "asset_id": str(insp.asset_id),
        "asset_name": asset.name if asset else None,
        "asset_tag": asset.asset_tag if asset else None,
        "decision": insp.decision,
        "status": insp.status,
        "severity": insp.severity,
        "top_label": insp.top_label,
        "top_score": insp.top_score,
        "defect_count": insp.defect_count,
        "inference_ms": insp.inference_ms,
        "model_key": insp.model_key,
        "model_version": insp.model_version,
        "overlay": insp.overlay,
        "data_quality": insp.data_quality,
        "created_at": insp.created_at.isoformat(),
        "image": {
            "id": str(img.id),
            "filename": img.original_filename,
            "width": img.width,
            "height": img.height,
            "checksum": img.checksum,
            "url": f"/api/v1/inspections/{insp.id}/image",
            "heatmap_url": f"/api/v1/inspections/{insp.id}/heatmap" if insp.heatmap_path else None,
            "source": img.source,
            "is_demo": img.is_demo,
        },
        "predictions": [{"label": pr.label, "confidence": pr.confidence, "bbox": pr.bbox, "area_fraction": pr.area_fraction} for pr in preds],
        "reviews": [
            {"verdict": r.verdict, "notes": r.notes, "corrected_label": r.corrected_label, "at": r.created_at.isoformat()}
            for r in reviews
        ],
    }


@router.post("/inspections", summary="Upload an image and run inspection", status_code=201)
def create_inspection(
    request: Request,
    db: DbSession,
    p: Annotated[Principal, Depends(require("inspection:write"))],
    asset_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    profile_id: Annotated[uuid.UUID | None, Form()] = None,
    captured_at: Annotated[str | None, Form()] = None,
):
    asset = org_get(db, Asset, p.organisation_id, asset_id)
    if asset is None:
        raise HTTPException(404, "Asset not found")
    content = file.file.read()
    try:
        pil, quality = vision_service.validate_image_bytes(content, file.content_type)
    except vision_service.VisionError as exc:
        raise HTTPException(422, str(exc)) from exc
    if profile_id and not org_get(db, InspectionProfile, p.organisation_id, profile_id):
        raise HTTPException(404, "Inspection profile not found")

    model_key = "msdd-cls-v1"
    if profile_id:
        prof = db.get(InspectionProfile, profile_id)
        model_key = prof.model_key

    try:
        payload = vision_service.load_model(model_key)
    except vision_service.VisionError as exc:
        # Model unavailable for this profile: persist an honest `unsupported`
        # inspection (image kept, no invented scores) so history stays complete.
        insp = vision_service.save_inspection(
            db, p.organisation_id, asset, content, file.filename or "upload.jpg",
            file.content_type or "image/jpeg", profile_id, p.user.id, model_key,
            overlay=None, quality_meta=quality, heatmap_png=b"",
            override={"reason": str(exc)},
        )
        audit(db, p, "inspection.unsupported", "inspection", str(insp.id), {"reason": str(exc)}, request)
        db.commit()
        return _inspection_payload(insp, db)

    import cv2
    import numpy as np

    arr = np.frombuffer(content, dtype=np.uint8)
    bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if bgr is None:
        raise HTTPException(422, "Could not decode image")
    overlay = vision_service.predict(payload, bgr)
    heat = overlay.pop("heatmap")
    import cv2 as _cv2

    heat_png = _cv2.imencode(".png", (heat * 255).astype(np.uint8))[1].tobytes()

    insp = vision_service.save_inspection(
        db, p.organisation_id, asset, content, file.filename or "upload.jpg",
        file.content_type or "image/jpeg", profile_id, p.user.id, model_key, overlay, quality, heat_png,
    )
    audit(db, p, "inspection.create", "inspection", str(insp.id), {"decision": insp.decision, "label": insp.top_label}, request)
    db.commit()
    return _inspection_payload(insp, db)


@router.get("/inspections", response_model=Page[dict], summary="Inspection history with filters")
def list_inspections(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    asset_id: uuid.UUID | None = None,
    decision: str | None = None,
    status: str | None = None,
    sort: str = "-created_at",
    page: int = 1,
    page_size: int = 25,
):
    stmt = select(Inspection).where(Inspection.organisation_id == p.organisation_id)
    if asset_id:
        stmt = stmt.where(Inspection.asset_id == asset_id)
    if decision:
        stmt = stmt.where(Inspection.decision == decision)
    if status:
        stmt = stmt.where(Inspection.status == status)
    stmt = apply_sort(stmt, Inspection, sort, Inspection.created_at.desc())
    rows, total = paginate(db, stmt, None, page, page_size)
    items = [_inspection_payload(r, db) for r in rows]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/inspections/{inspection_id}", summary="Inspection detail")
def get_inspection(inspection_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    insp = org_get(db, Inspection, p.organisation_id, inspection_id)
    if insp is None:
        raise HTTPException(404, "Inspection not found")
    return _inspection_payload(insp, db)


@router.get("/inspections/{inspection_id}/image", summary="Inspection image (org-scoped)")
def get_inspection_image(inspection_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    insp = org_get(db, Inspection, p.organisation_id, inspection_id)
    if insp is None:
        raise HTTPException(404, "Inspection not found")
    img = db.get(InspectionImage, insp.image_id)
    if img is None:
        raise HTTPException(404, "Image missing")
    return FileResponse(img.storage_path, media_type=img.mime_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/inspections/{inspection_id}/heatmap", summary="Anomaly/defect heatmap")
def get_inspection_heatmap(inspection_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    insp = org_get(db, Inspection, p.organisation_id, inspection_id)
    if insp is None or not insp.heatmap_path:
        raise HTTPException(404, "Heatmap not available")
    return FileResponse(insp.heatmap_path, media_type="image/png")


@router.post("/inspections/{inspection_id}/review", summary="Human review (confirm / reject / rework)")
def review_inspection(
    inspection_id: uuid.UUID, body: ReviewIn, request: Request, db: DbSession,
    p: Annotated[Principal, Depends(require("inspection:review"))],
):
    insp = org_get(db, Inspection, p.organisation_id, inspection_id)
    if insp is None:
        raise HTTPException(404, "Inspection not found")
    insp.status = {"confirmed": "confirmed", "rejected": "rejected", "rework": "reworked"}[body.verdict]
    db.add(InspectionReview(
        organisation_id=p.organisation_id, inspection_id=insp.id, reviewer_id=p.user.id,
        verdict=body.verdict, corrected_label=body.corrected_label, notes=body.notes,
    ))
    audit(db, p, f"inspection.{body.verdict}", "inspection", str(insp.id), {"notes": body.notes}, request)
    db.commit()
    return {"detail": f"Inspection {body.verdict}", "status": insp.status}


@router.get("/inspections/{inspection_id}/export.csv", summary="Export inspection as CSV")
def export_inspection_csv(inspection_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    insp = org_get(db, Inspection, p.organisation_id, inspection_id)
    if insp is None:
        raise HTTPException(404, "Inspection not found")
    data = _inspection_payload(insp, db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["field", "value"])
    for k in ("id", "asset_name", "asset_tag", "decision", "status", "severity", "top_label", "top_score", "defect_count", "model_key", "model_version", "created_at"):
        w.writerow([k, data.get(k)])
    w.writerow([])
    w.writerow(["label", "confidence", "bbox", "area_fraction"])
    for pr in data["predictions"]:
        w.writerow([pr["label"], pr["confidence"], pr["bbox"], pr["area_fraction"]])
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="inspection-{insp.id}.csv"'},
    )

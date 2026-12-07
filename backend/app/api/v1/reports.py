"""Reports API."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DbSession, Principal, audit, current_principal
from app.db.models import Organisation, Report
from app.services import reports as report_service

router = APIRouter(tags=["reports"])


class ReportIn(BaseModel):
    kind: str
    days: int = Field(default=30, ge=1, le=365)
    facility_id: str | None = None
    asset_id: str | None = None
    format: str = Field(default="pdf", pattern="^(pdf|csv)$")


@router.get("/reports/kinds")
def report_kinds():
    return [{"kind": k, "label": v} for k, v in report_service.REPORT_KINDS.items()]


@router.post("/reports", status_code=201, summary="Generate a report from live records")
def create_report(body: ReportIn, request: Request, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    org = db.get(Organisation, p.organisation_id)
    try:
        path, mime = report_service.generate_report(
            db, p.organisation_id, org.name, body.kind,
            {"days": body.days, "facility_id": body.facility_id, "asset_id": body.asset_id}, body.format,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    rep = Report(
        organisation_id=p.organisation_id, kind=body.kind, params=body.model_dump(),
        status="ready", file_path=str(path), format=body.format, created_by=p.user.id,
    )
    db.add(rep)
    audit(db, p, "report.generate", "report", str(rep.id), {"kind": body.kind, "format": body.format}, request)
    db.commit()
    return {"id": str(rep.id), "kind": rep.kind, "format": rep.format, "filename": path.name,
            "download_url": f"/api/v1/reports/{rep.id}/download"}


@router.get("/reports", summary="Report history")
def list_reports(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rows = db.scalars(select(Report).where(Report.organisation_id == p.organisation_id).order_by(Report.created_at.desc()).limit(50)).all()
    return [
        {"id": str(r.id), "kind": r.kind, "format": r.format, "status": r.status,
         "params": r.params, "created_at": r.created_at.isoformat(),
         "download_url": f"/api/v1/reports/{r.id}/download"}
        for r in rows
    ]


@router.get("/reports/{report_id}/download")
def download_report(report_id: uuid.UUID, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    rep = db.scalar(select(Report).where(Report.id == report_id, Report.organisation_id == p.organisation_id))
    if rep is None or not rep.file_path:
        raise HTTPException(404, "Report not found")
    mime = "application/pdf" if rep.format == "pdf" else "text/csv"
    return FileResponse(rep.file_path, media_type=mime, filename=f"orbit-{rep.kind}.{rep.format}")

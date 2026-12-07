"""Operational overview — every number comes from the database."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text

from app.api.deps import DbSession, Principal, current_principal
from app.db.models import (
    Anomaly,
    Asset,
    DataSource,
    Facility,
    Inspection,
    MaintenanceTask,
    Notification,
    ProductionLine,
    SensorReading,
    TelemetryBatch,
)

router = APIRouter(tags=["overview"])


@router.get("/overview", summary="Dashboard KPIs, charts and recent activity (org-scoped)")
def overview(
    db: DbSession,
    p: Annotated[Principal, Depends(current_principal)],
    facility_id: str | None = None,
    days: int = 14,
):
    org = p.organisation_id
    fac_filter = None
    if facility_id:
        import uuid as _uuid

        fac_filter = _uuid.UUID(facility_id)

    asset_q = select(Asset).where(Asset.organisation_id == org, Asset.kind == "machine")
    if fac_filter:
        asset_q = asset_q.where(Asset.facility_id == fac_filter)
    asset_ids = [r.id for r in db.scalars(asset_q).all()]

    status_counts = dict.fromkeys(["operational", "idle", "under_review", "maintenance", "decommissioned"], 0)
    for row in db.execute(
        select(Asset.status, func.count()).where(Asset.organisation_id == org, Asset.kind == "machine").group_by(Asset.status)
    ):
        status_counts[row[0]] = row[1]

    since = datetime.now(UTC) - timedelta(days=days)
    open_findings = db.scalar(
        select(func.count()).select_from(Inspection).where(
            Inspection.organisation_id == org, Inspection.decision.in_(["fail", "review"]), Inspection.status == "open"
        )
    ) or 0
    critical_findings = db.scalar(
        select(func.count()).select_from(Inspection).where(
            Inspection.organisation_id == org, Inspection.status == "open", Inspection.decision == "fail", Inspection.severity == "critical"
        )
    ) or 0
    high_findings = db.scalar(
        select(func.count()).select_from(Inspection).where(
            Inspection.organisation_id == org, Inspection.status == "open", Inspection.decision == "fail", Inspection.severity == "high"
        )
    ) or 0
    active_anomalies = db.scalar(
        select(func.count()).select_from(Anomaly).where(Anomaly.organisation_id == org, Anomaly.status == "open")
    ) or 0
    open_tasks = db.scalar(
        select(func.count()).select_from(MaintenanceTask).where(
            MaintenanceTask.organisation_id == org, MaintenanceTask.status.notin_(["resolved", "closed", "rejected"])
        )
    ) or 0
    overdue_tasks = db.scalar(
        select(func.count()).select_from(MaintenanceTask).where(
            MaintenanceTask.organisation_id == org,
            MaintenanceTask.status.notin_(["resolved", "closed", "rejected"]),
            MaintenanceTask.due_date.isnot(None),
            MaintenanceTask.due_date < datetime.now(UTC),
        )
    ) or 0

    # Inspection activity series
    insp_series = []
    for offset in range(days - 1, -1, -1):
        d0 = (datetime.now(UTC) - timedelta(days=offset)).replace(hour=0, minute=0, second=0, microsecond=0)
        d1 = d0 + timedelta(days=1)
        insp_series.append({"date": d0.date().isoformat(), "start": d0, "end": d1})
    day_expr = func.date_trunc(text("'day'"), Inspection.created_at)
    counts = {(r[0].date(), r[1]): r[2] for r in db.execute(
        select(day_expr, Inspection.decision, func.count())
        .where(Inspection.organisation_id == org, Inspection.created_at >= since)
        .group_by(day_expr, Inspection.decision)
    )}
    inspection_trend = []
    for pt in insp_series:
        d = pt["start"].date()
        inspection_trend.append({
            "date": pt["date"],
            "pass": counts.get((d, "pass"), 0),
            "review": counts.get((d, "review"), 0),
            "fail": counts.get((d, "fail"), 0),
        })

    # Anomaly severity split
    severity = dict.fromkeys(["low", "medium", "high", "critical"], 0)
    for row in db.execute(
        select(Anomaly.severity, func.count()).where(Anomaly.organisation_id == org, Anomaly.status == "open").group_by(Anomaly.severity)
    ):
        severity[row[0]] = row[1]

    # Recent machine events (unified timeline)
    events: list[dict] = []
    for a, at, sev, st in db.execute(
        select(Anomaly.asset_id, Anomaly.detected_at, Anomaly.severity, Anomaly.status)
        .where(Anomaly.organisation_id == org).order_by(Anomaly.detected_at.desc()).limit(8)
    ):
        events.append({"type": "anomaly", "at": at, "severity": sev, "status": st, "asset_id": str(a)})
    for a, at, dec, lbl in db.execute(
        select(Inspection.asset_id, Inspection.created_at, Inspection.decision, Inspection.top_label)
        .where(Inspection.organisation_id == org).order_by(Inspection.created_at.desc()).limit(8)
    ):
        events.append({"type": "inspection", "at": at, "decision": dec, "label": lbl, "asset_id": str(a)})
    for ref, at, title, st in db.execute(
        select(MaintenanceTask.ref, MaintenanceTask.created_at, MaintenanceTask.title, MaintenanceTask.status)
        .where(MaintenanceTask.organisation_id == org).order_by(MaintenanceTask.created_at.desc()).limit(6)
    ):
        events.append({"type": "task", "at": at, "ref": ref, "title": title, "status": st})
    events.sort(key=lambda e: e["at"], reverse=True)
    asset_names = {a.id: a.name for a in db.scalars(select(Asset).where(Asset.organisation_id == org)).all()}
    for e in events:
        e["at"] = e["at"].isoformat() if e.get("at") else None
        if "asset_id" in e:
            e["asset_name"] = asset_names.get(uuid.UUID(e["asset_id"]), "Unknown asset")

    latest_batch = db.scalar(
        select(TelemetryBatch).where(TelemetryBatch.organisation_id == org).order_by(TelemetryBatch.created_at.desc()).limit(1)
    )
    last_reading = db.scalar(select(func.max(SensorReading.ingested_at)).where(SensorReading.organisation_id == org))

    facilities = db.scalars(select(Facility).where(Facility.organisation_id == org).order_by(Facility.name)).all()
    lines = db.scalars(select(ProductionLine).where(ProductionLine.organisation_id == org)).all()

    # Per-facility health summary
    fac_summary = []
    for f in facilities:
        f_assets = [a for a in db.scalars(select(Asset).where(Asset.organisation_id == org, Asset.facility_id == f.id, Asset.kind == "machine")).all()]
        f_ids = [a.id for a in f_assets]
        crit = db.scalar(select(func.count()).select_from(Anomaly).where(Anomaly.organisation_id == org, Anomaly.asset_id.in_(f_ids), Anomaly.status == "open", Anomaly.severity.in_(["high", "critical"]))) if f_ids else 0
        fac_summary.append({
            "facility_id": str(f.id), "name": f.name, "code": f.code,
            "machines": len(f_assets),
            "operational": sum(1 for a in f_assets if a.status == "operational"),
            "attention": int(crit or 0), "is_demo": f.is_demo,
        })

    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.organisation_id == org, Notification.user_id == p.user.id, Notification.read_at.is_(None))) or 0

    return {
        "kpis": {
            "facilities": len(facilities),
            "production_lines": len(lines),
            "machines": len(asset_ids),
            "status_counts": status_counts,
            "open_findings": int(open_findings),
            "critical_findings": int(critical_findings),
            "high_findings": int(high_findings),
            "active_anomalies": int(active_anomalies),
            "open_tasks": int(open_tasks),
            "overdue_tasks": int(overdue_tasks),
            "unread_notifications": int(unread),
        },
        "inspection_trend": inspection_trend,
        "anomaly_severity": severity,
        "recent_events": events[:14],
        "facilities": fac_summary,
        "ingestion": {
            "last_batch_at": latest_batch.created_at.isoformat() if latest_batch else None,
            "last_batch_status": latest_batch.status if latest_batch else None,
            "last_reading_at": last_reading.isoformat() if last_reading else None,
            "sources": db.scalar(select(func.count()).select_from(DataSource).where(DataSource.organisation_id == org)) or 0,
        },
        "meta": {
            "demo_mode": p.membership.organisation.is_demo,
            "generated_at": datetime.now(UTC).isoformat(),
            "period_days": days,
        },
    }

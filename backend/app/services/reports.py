"""PDF/CSV report generation — reflects actual database records only."""
from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    Anomaly,
    Asset,
    Facility,
    Inspection,
    MaintenanceTask,
    ModelRegistry,
)

INK = colors.HexColor("#151B1D")
TEAL = colors.HexColor("#19B7A5")
SLATE = colors.HexColor("#718083")
LIGHT = colors.HexColor("#F4F4EE")
AMBER = colors.HexColor("#E5A93D")
CORAL = colors.HexColor("#E46D56")

REPORT_KINDS = {
    "machine_health": "Machine health report",
    "inspection": "Inspection report",
    "anomaly": "Anomaly report",
    "maintenance": "Maintenance history",
    "facility_reliability": "Facility reliability summary",
    "activity": "Operational activity report",
}


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("H1x", parent=ss["Heading1"], textColor=INK, fontSize=18, spaceAfter=4))
    ss.add(ParagraphStyle("Meta", parent=ss["Normal"], textColor=SLATE, fontSize=8.5))
    ss.add(ParagraphStyle("Small", parent=ss["Normal"], fontSize=8, leading=10))
    ss.add(ParagraphStyle("Cell", parent=ss["Normal"], fontSize=7.6, leading=9))
    # reportlab's sample sheet ships H1 but not H2; define a brand-consistent one.
    ss.add(ParagraphStyle("H2", parent=ss["Heading1"], fontSize=12.5, leading=15, spaceBefore=12, spaceAfter=4, textColor=INK))
    return ss


def _header(story, ss, title: str, org_name: str, period: str, meta_lines: list[str]):
    story.append(Paragraph("ORBIT &nbsp;|&nbsp; Industrial Intelligence", ss["Meta"]))
    story.append(Paragraph(title, ss["H1x"]))
    story.append(Paragraph(f"Organisation: <b>{org_name}</b> &nbsp;•&nbsp; Reporting period: {period}", ss["Small"]))
    story.append(Paragraph("Generated: " + datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), ss["Meta"]))
    for line in meta_lines:
        story.append(Paragraph(line, ss["Meta"]))
    story.append(Spacer(1, 6 * mm))


def _table(rows: list[list[str]], widths=None, header_bg=INK) -> Table:
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), LIGHT),
        ("FONTSIZE", (0, 0), (-1, -1), 7.4),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7F8F6")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D8DDD9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _footer(story, ss, limitations: list[str]):
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph("Data sources &amp; limitations", ss["H2"]))
    for lim in limitations:
        story.append(Paragraph(f"• {lim}", ss["Small"]))
    story.append(Paragraph(
        "ORBIT is an advisory platform. It does not control machinery and does not replace certified safety systems. "
        "All maintenance actions must be reviewed and approved by authorised personnel.", ss["Meta"]))


def generate_report(
    db: Session,
    organisation_id: uuid.UUID,
    org_name: str,
    kind: str,
    params: dict,
    fmt: str = "pdf",
) -> tuple[Path, str]:
    if kind not in REPORT_KINDS:
        raise ValueError(f"Unknown report kind. One of: {list(REPORT_KINDS)}")
    days = int(params.get("days", 30))
    since = datetime.now(UTC) - timedelta(days=days)
    facility_id = params.get("facility_id")
    asset_id = params.get("asset_id")
    period = f"last {days} days (since {since.date().isoformat()})"

    assets_q = select(Asset).where(Asset.organisation_id == organisation_id, Asset.kind == "machine")
    if facility_id:
        assets_q = assets_q.where(Asset.facility_id == uuid.UUID(facility_id))
    if asset_id:
        assets_q = assets_q.where(Asset.id == uuid.UUID(asset_id))
    assets = db.scalars(assets_q.order_by(Asset.name)).all()
    asset_map = {a.id: a for a in assets}
    ids = list(asset_map)
    facilities = {f.id: f for f in db.scalars(select(Facility).where(Facility.organisation_id == organisation_id)).all()}

    out_dir = Path(settings.storage_root) / "reports" / str(organisation_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{kind}-{stamp}.{fmt}"

    # ------------------------- CSV -------------------------
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["ORBIT report", REPORT_KINDS[kind]])
        w.writerow(["Organisation", org_name])
        w.writerow(["Period", period])
        w.writerow(["Generated", datetime.now(UTC).isoformat()])
        w.writerow([])
        if kind in ("machine_health", "facility_reliability", "activity"):
            w.writerow(["asset_tag", "name", "status", "facility", "open_anomalies", "open_tasks", "last_inspection"])
            for a in assets:
                anoms = db.scalars(select(Anomaly).where(Anomaly.asset_id == a.id, Anomaly.status == "open")).all()
                tasks = db.scalars(select(MaintenanceTask).where(MaintenanceTask.asset_id == a.id, MaintenanceTask.status.notin_(["resolved", "closed", "rejected"]))).all()
                insp = db.scalar(select(Inspection).where(Inspection.asset_id == a.id).order_by(Inspection.created_at.desc()).limit(1))
                w.writerow([a.asset_tag, a.name, a.status, facilities[a.facility_id].name if a.facility_id in facilities else "",
                            len(anoms), len(tasks), insp.created_at.date().isoformat() if insp else ""])
        if kind in ("inspection", "activity"):
            w.writerow([])
            w.writerow(["inspection_id", "asset_tag", "decision", "status", "label", "score", "severity", "model", "created_at"])
            for i in db.scalars(select(Inspection).where(Inspection.organisation_id == organisation_id, Inspection.asset_id.in_(ids), Inspection.created_at >= since).order_by(Inspection.created_at.desc()).limit(500)).all():
                a = asset_map.get(i.asset_id)
                w.writerow([str(i.id), a.asset_tag if a else "", i.decision, i.status, i.top_label, i.top_score, i.severity or "", f"{i.model_key}@{i.model_version}", i.created_at.isoformat()])
        if kind in ("anomaly", "activity", "machine_health"):
            w.writerow([])
            w.writerow(["anomaly_id", "asset_tag", "severity", "status", "score", "detected_at", "leading_signal", "simulated_data"])
            for an in db.scalars(select(Anomaly).where(Anomaly.organisation_id == organisation_id, Anomaly.asset_id.in_(ids), Anomaly.detected_at >= since).order_by(Anomaly.detected_at.desc()).limit(500)).all():
                a = asset_map.get(an.asset_id)
                w.writerow([str(an.id), a.asset_tag if a else "", an.severity, an.status, an.score, an.detected_at.isoformat(),
                            an.contributors[0]["channel"] if an.contributors else "", an.is_simulated_data])
        if kind in ("maintenance", "activity", "facility_reliability"):
            w.writerow([])
            w.writerow(["task_ref", "asset_tag", "title", "priority", "status", "due_date", "created_at", "completed_at"])
            for t in db.scalars(select(MaintenanceTask).where(MaintenanceTask.organisation_id == organisation_id, MaintenanceTask.asset_id.in_(ids), MaintenanceTask.created_at >= since).order_by(MaintenanceTask.created_at.desc()).limit(500)).all():
                a = asset_map.get(t.asset_id)
                w.writerow([t.ref, a.asset_tag if a else "", t.title, t.priority, t.status,
                            t.due_date.isoformat() if t.due_date else "", t.created_at.isoformat(),
                            t.completed_at.isoformat() if t.completed_at else ""])
        path.write_text(buf.getvalue())
        return path, "text/csv"

    # ------------------------- PDF -------------------------
    ss = _styles()
    story: list = []
    models = db.scalars(select(ModelRegistry)).all()
    model_meta = [f"Model: {m.key}@{m.version} ({m.task})" for m in models if m.status == "active"][:4]
    _header(story, ss, REPORT_KINDS[kind], org_name, period, model_meta)

    demo_assets = [a for a in assets if a.is_demo]
    if demo_assets:
        story.append(Paragraph(
            f"<font color='#9A6B00'><b>Demonstration data notice:</b> {len(demo_assets)} of {len(assets)} machines in this report "
            "are demonstration assets with simulated telemetry. Figures describe the demo environment, not a real plant.</font>", ss["Small"]))
        story.append(Spacer(1, 3 * mm))

    if kind in ("machine_health", "facility_reliability", "activity"):
        story.append(Paragraph("Asset health summary", ss["H2"]))
        rows = [["Asset tag", "Name", "Status", "Facility", "Open anomalies", "Open tasks", "Last inspection"]]
        for a in assets[:60]:
            anoms = db.scalars(select(Anomaly).where(Anomaly.asset_id == a.id, Anomaly.status == "open")).all()
            tasks = db.scalars(select(MaintenanceTask).where(MaintenanceTask.asset_id == a.id, MaintenanceTask.status.notin_(["resolved", "closed", "rejected"]))).all()
            insp = db.scalar(select(Inspection).where(Inspection.asset_id == a.id).order_by(Inspection.created_at.desc()).limit(1))
            rows.append([a.asset_tag, a.name[:34], a.status, (facilities[a.facility_id].name[:18] if a.facility_id in facilities else "—"),
                         str(len(anoms)), str(len(tasks)), insp.created_at.strftime("%Y-%m-%d") if insp else "—"])
        story.append(_table(rows, widths=[24*mm, 44*mm, 22*mm, 28*mm, 20*mm, 16*mm, 22*mm]))
        story.append(Spacer(1, 5 * mm))

    if kind in ("inspection", "activity"):
        story.append(Paragraph("Inspection findings", ss["H2"]))
        rows = [["Date", "Asset", "Decision", "Label", "Score", "Severity", "Review status"]]
        for i in db.scalars(select(Inspection).where(Inspection.organisation_id == organisation_id, Inspection.asset_id.in_(ids), Inspection.created_at >= since).order_by(Inspection.created_at.desc()).limit(60)).all():
            a = asset_map.get(i.asset_id)
            rows.append([i.created_at.strftime("%Y-%m-%d"), a.asset_tag if a else "—", i.decision.upper(), (i.top_label or "—"), f"{i.top_score:.3f}" if i.top_score is not None else "—", i.severity or "—", i.status])
        story.append(_table(rows, widths=[22*mm, 26*mm, 20*mm, 26*mm, 16*mm, 18*mm, 24*mm]))
        story.append(Spacer(1, 5 * mm))

    if kind in ("anomaly", "activity", "machine_health"):
        story.append(Paragraph("Anomaly events", ss["H2"]))
        rows = [["Detected", "Asset", "Severity", "Score", "Leading signal", "Status", "Data"]]
        for an in db.scalars(select(Anomaly).where(Anomaly.organisation_id == organisation_id, Anomaly.asset_id.in_(ids), Anomaly.detected_at >= since).order_by(Anomaly.detected_at.desc()).limit(60)).all():
            a = asset_map.get(an.asset_id)
            rows.append([an.detected_at.strftime("%Y-%m-%d %H:%M"), a.asset_tag if a else "—", an.severity.upper(), f"{an.score:.2f}",
                         an.contributors[0]["channel"] if an.contributors else "—", an.status, "SIMULATED" if an.is_simulated_data else "recorded"])
        story.append(_table(rows, widths=[30*mm, 26*mm, 18*mm, 14*mm, 24*mm, 18*mm, 22*mm]))
        story.append(Spacer(1, 5 * mm))

    if kind in ("maintenance", "activity", "facility_reliability"):
        story.append(Paragraph("Maintenance tasks", ss["H2"]))
        rows = [["Ref", "Asset", "Title", "Priority", "Status", "Due", "Completed"]]
        for t in db.scalars(select(MaintenanceTask).where(MaintenanceTask.organisation_id == organisation_id, MaintenanceTask.asset_id.in_(ids), MaintenanceTask.created_at >= since).order_by(MaintenanceTask.created_at.desc()).limit(60)).all():
            a = asset_map.get(t.asset_id)
            rows.append([t.ref, a.asset_tag if a else "—", t.title[:38], t.priority, t.status,
                         t.due_date.strftime("%Y-%m-%d") if t.due_date else "—",
                         t.completed_at.strftime("%Y-%m-%d") if t.completed_at else "—"])
        story.append(_table(rows, widths=[18*mm, 22*mm, 48*mm, 16*mm, 22*mm, 20*mm, 20*mm]))

    limitations = [
        "Records reflect data in ORBIT at generation time; nothing is estimated or back-filled.",
        "Anomaly scores measure deviation from the asset's fitted baseline window — they are not failure probabilities.",
        "Vision models are evaluated on the datasets documented in model registry; performance on other surfaces/materials is unknown.",
        "Remaining-useful-life is not reported by this system.",
    ]
    _footer(story, ss, limitations)

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=16*mm, rightMargin=16*mm, topMargin=14*mm, bottomMargin=14*mm,
                            title=f"ORBIT {REPORT_KINDS[kind]}", author="ORBIT")
    doc.build(story)
    return path, "application/pdf"

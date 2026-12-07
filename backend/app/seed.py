"""Seed a coherent, clearly-labelled demonstration environment.

Creates:
  * Demo organisation "Meridian Precision Works (Demo)" — is_demo=True everywhere.
  * One facility, two production lines, 8 machines with realistic categories/specs.
  * Sensors + 21 days of DEMONSTRATION telemetry (labelled is_simulated=True).
  * Anomaly baselines fitted and anomalies detected through the real pipeline.
  * Inspection profiles, model registry entries (from real training artifacts).
  * Knowledge documents indexed through the real RAG pipeline.
  * Inspection records from real MSDD test images through the real model.
  * Maintenance tasks, comments, digital twin layout, notifications.

Idempotent: re-running does nothing if the demo org exists (unless --force).
Usage: python -m app.seed [--force]
"""
from __future__ import annotations

import json
import random
import sys
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.models import (  # noqa: E402
    Asset,
    AssetCategory,
    DataSource,
    DigitalTwinLayout,
    DigitalTwinObject,
    Facility,
    InspectionProfile,
    KnowledgeSource,
    MaintenanceComment,
    MaintenanceTask,
    Membership,
    ModelRegistry,
    Notification,
    Organisation,
    ProductionLine,
    SensorDefinition,
    SensorReading,
    TelemetryBatch,
    User,
)
from app.db.session import SessionLocal  # noqa: E402
from app.services import rag, simulator  # noqa: E402

DEMO_SLUG = "meridian-precision-demo"
DEMO_EMAIL = "demo@orbit.industrial"
DEMO_PASSWORD = "OrbitDemo!2026"

MACHINES = [
    # (name, tag, category, line, manufacturer, model, serial, status, location, instruments, fault)
    ("Coolant Pump CP-200", "MPW-PMP-001", "Pump", "LINE-A", "Grundflo (demo)", "CP-200", "CP2-88213", "operational", "Cell A1", ["vibration", "temperature", "pressure", "current"], "bearing"),
    ("Spindle CNC S-08", "MPW-CNC-008", "CNC Equipment", "LINE-A", "DemoTec", "VMC-750", "VM-4471", "operational", "Cell A2", ["vibration", "current", "speed", "temperature"], "imbalance"),
    ("Conveyor C-2", "MPW-CNV-002", "Conveyor", "LINE-A", "MoveLin", "BL-40", "BL-9910", "idle", "Cell A3", ["vibration", "current", "speed"], None),
    ("Hydraulic Press H-450", "MPW-HYD-450", "Hydraulic Equipment", "LINE-B", "PressWorks (demo)", "H-450", "H45-1207", "under_review", "Cell B1", ["pressure", "temperature", "current", "vibration"], "pressure_drop"),
    ("Main Drive Motor M-12", "MPW-MTR-012", "Motor", "LINE-B", "ElectroDrive", "IE3-45kW", "ED-33210", "operational", "Cell B2", ["vibration", "temperature", "current", "speed"], "overheat"),
    ("Compressor K-3", "MPW-CMP-003", "Compressor", "LINE-B", "AirCore (demo)", "SC-75", "AC-5512", "maintenance", "Cell B3", ["pressure", "vibration", "temperature", "current"], None),
    ("Extraction Fan F-7", "MPW-FAN-007", "Industrial Fan", "LINE-B", "VentiPro", "AX-900", "AX-7781", "operational", "Roof Bay", ["vibration", "current", "temperature"], None),
    ("Bearing Test Rig BR-1", "MPW-BRG-001", "Bearings", "LINE-A", "LabScale", "BR-01", "BR-0042", "operational", "Lab Corner", ["vibration", "temperature", "speed"], "bearing"),
]

SENSOR_META = {
    "vibration": ("Bearing vibration", "mm/s", 0, 30, 900),
    "temperature": ("Housing temperature", "°C", -10, 160, 900),
    "pressure": ("Line pressure", "bar", 0, 20, 900),
    "current": ("Motor current", "A", 0, 80, 900),
    "speed": ("Rotational speed", "rpm", 0, 4000, 900),
}


def ensure_model_registry(db) -> None:
    """Register models from real training artifacts, metrics read from disk."""
    artifacts = ROOT / "ml" / "artifacts"
    vision_metrics_path = artifacts / "vision" / "msdd-cls-v1.metrics.json"
    if vision_metrics_path.exists():
        m = json.loads(vision_metrics_path.read_text())
        existing = db.scalar(select(ModelRegistry).where(ModelRegistry.key == "msdd-cls-v1", ModelRegistry.version == "1.0"))
        if existing is None:
            db.add(ModelRegistry(
                key="msdd-cls-v1", version="1.0", task="vision_classification_detection",
                framework="sklearn-hist-gradient-boosting + logistic-regression",
                artifact_path="ml/artifacts/vision/msdd-cls-v1.joblib",
                artifact_checksum=m["performance"]["artifact_sha256"],
                metrics=m["test"], provenance={
                    "dataset": m["dataset"], "method": m["method"], "trained_at": m["trained_at"] if "trained_at" in m else None,
                    "validation": m["validation"], "performance": m["performance"],
                },
                limitations=" ".join(m["limitations"]), status="active",
            ))
            from app.db.models import ModelEvaluation

            db.flush()
            row = db.scalar(select(ModelRegistry).where(ModelRegistry.key == "msdd-cls-v1", ModelRegistry.version == "1.0"))
            db.add(ModelEvaluation(
                model_id=row.id, dataset_name=m["dataset"]["name"], dataset_version=m["dataset"]["hf_source"],
                split="test", metrics=m["test"], report_path="ml/artifacts/vision/msdd-cls-v1.metrics.json",
                environment={"hardware": m["performance"]["hardware"]},
            ))
    anomaly_metrics_path = artifacts / "anomaly" / "evaluation.json"
    existing = db.scalar(select(ModelRegistry).where(ModelRegistry.key == "orbit-anomaly-v1", ModelRegistry.version == "1.0"))
    if existing is None:
        metrics = {}
        if anomaly_metrics_path.exists():
            metrics = json.loads(anomaly_metrics_path.read_text())
        db.add(ModelRegistry(
            key="orbit-anomaly-v1", version="1.0", task="anomaly_detection",
            framework="robust-z (median/MAD) + IsolationForest",
            artifact_path="ml/artifacts/anomaly/evaluation.json",
            metrics=metrics.get("test", {}),
            provenance={
                "datasets": metrics.get("datasets", {}),
                "method": metrics.get("method", {}),
                "evaluated_at": metrics.get("evaluated_at"),
            },
            limitations=metrics.get("limitations_summary", "Anomaly scores are deviations from a fitted baseline window, not failure probabilities. Not an RUL model."),
            status="active",
        ))
        db.flush()
        from app.db.models import ModelEvaluation

        row = db.scalar(select(ModelRegistry).where(ModelRegistry.key == "orbit-anomaly-v1", ModelRegistry.version == "1.0"))
        if metrics.get("test"):
            db.add(ModelEvaluation(
                model_id=row.id, dataset_name=metrics.get("datasets", {}).get("primary", "NASA C-MAPSS FD001 + UCI AI4I 2020"),
                dataset_version=metrics.get("datasets", {}).get("versions"), split="test",
                metrics=metrics["test"], report_path="ml/artifacts/anomaly/evaluation.json",
                environment={"hardware": metrics.get("environment", {})},
            ))
    # Retrieval embedder used by ORBIT Intelligence (RAG). Metrics come from
    # ml/artifacts/rag/retrieval_evaluation.json — a small labelled demo set.
    rag_metrics_path = artifacts / "rag" / "retrieval_evaluation.json"
    existing = db.scalar(select(ModelRegistry).where(ModelRegistry.key == "orbit-idf-hashing-768-v1", ModelRegistry.version == "1.0"))
    if existing is None and rag_metrics_path.exists():
        rag = json.loads(rag_metrics_path.read_text())
        best = next((e for e in rag.get("embedders", []) if "idf" in e["embedder"]), None)
        db.add(ModelRegistry(
            key="orbit-idf-hashing-768-v1", version="1.0", task="retrieval_embedding",
            framework="signed hashing + corpus IDF weighting",
            artifact_path="ml/artifacts/rag/retrieval_evaluation.json",
            metrics={k: best[k] for k in ("hit_rate@1", "mrr@5", "ndcg@5")} if best else {},
            provenance={"corpus": rag.get("corpus", {}), "generated_at": rag.get("generated_at"), "caveat": rag.get("caveat")},
            limitations=rag.get("caveat"),
            status="active",
        ))
        db.flush()
        from app.db.models import ModelEvaluation

        row = db.scalar(select(ModelRegistry).where(ModelRegistry.key == "orbit-idf-hashing-768-v1", ModelRegistry.version == "1.0"))
        if best:
            db.add(ModelEvaluation(
                model_id=row.id, dataset_name="ORBIT demonstration knowledge base (4 documents, 12 chunks)",
                split="labelled questions (n=12)", metrics={k: best[k] for k in ("hit_rate@1", "mrr@5", "ndcg@5")},
                report_path="ml/artifacts/rag/retrieval_evaluation.json", environment={},
            ))
    db.commit()


def seed(force: bool = False) -> None:
    db = SessionLocal()
    try:
        existing = db.scalar(select(Organisation).where(Organisation.slug == DEMO_SLUG))
        if existing and not force:
            print("Demo organisation already exists — skipping (use --force to reseed).")
            return
        if existing and force:
            db.delete(existing)
            db.commit()

        now = datetime.now(UTC)
        org = Organisation(
            name="Meridian Precision Works (Demo)", slug=DEMO_SLUG, industry="Precision metal components",
            country="Nigeria", is_demo=True,
            settings={"banner": "Demonstration environment. All telemetry is simulated."},
        )
        db.add(org)
        db.flush()

        demo_user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if demo_user is None:
            demo_user = User(email=DEMO_EMAIL, full_name="Ada Demo (Plant Manager)", password_hash=hash_password(DEMO_PASSWORD))
            db.add(demo_user)
            db.flush()
        db.add(Membership(user_id=demo_user.id, organisation_id=org.id, role="plant_manager"))
        engineer = db.scalar(select(User).where(User.email == "engineer@orbit.industrial"))
        if engineer is None:
            engineer = User(email="engineer@orbit.industrial", full_name="Tunde Okafor (Maintenance Engineer)", password_hash=hash_password(DEMO_PASSWORD))
            db.add(engineer)
            db.flush()
        db.add(Membership(user_id=engineer.id, organisation_id=org.id, role="maintenance_engineer"))
        inspector = db.scalar(select(User).where(User.email == "qc@orbit.industrial"))
        if inspector is None:
            inspector = User(email="qc@orbit.industrial", full_name="Ngozi Eze (Quality Inspector)", password_hash=hash_password(DEMO_PASSWORD))
            db.add(inspector)
            db.flush()
        db.add(Membership(user_id=inspector.id, organisation_id=org.id, role="quality_inspector"))
        db.flush()

        facility = Facility(
            organisation_id=org.id, name="Port Harcourt Machining Plant (Demo)", code="PHC-01",
            address="Demo address — Trans-Amadi Industrial Layout, Port Harcourt", timezone="Africa/Lagos", is_demo=True,
        )
        db.add(facility)
        db.flush()
        lines = {}
        for code, name, desc in [
            ("LINE-A", "Line A — Machining & Coolant", "Housings machined from cast blanks, coolant circulation, part inspection."),
            ("LINE-B", "Line B — Press & Drive Systems", "Hydraulic press forming, main drive train, compressed air."),
        ]:
            ln = ProductionLine(organisation_id=org.id, facility_id=facility.id, name=name, code=code, description=desc)
            db.add(ln)
            db.flush()
            lines[code] = ln

        for cat in ["Pump", "CNC Equipment", "Conveyor", "Hydraulic Equipment", "Motor", "Compressor", "Industrial Fan", "Bearings"]:
            db.add(AssetCategory(organisation_id=org.id, name=cat, description=f"Demo category: {cat}"))

        source = DataSource(
            organisation_id=org.id, name="ORBIT Demo Simulator", kind="simulator",
            config={"note": "Physically-motivated synthetic generator. Not real equipment telemetry.", "generator": "app/services/simulator.py"},
            status="active", last_seen_at=now,
        )
        db.add(source)
        db.flush()

        assets: list[Asset] = []
        for name, tag, category, line_code, maker, model, serial, status, location, instruments, _fault in MACHINES:
            a = Asset(
                organisation_id=org.id, facility_id=facility.id, production_line_id=lines[line_code].id,
                name=name, asset_tag=tag, category=category, manufacturer=maker, model=model, serial_number=serial,
                status=status, location=location, kind="machine", is_demo=True,
                description=f"Demonstration asset in the ORBIT sample facility ({category}).",
                specs={"demo": True, "category": category},
                installed_on=now - timedelta(days=random.randint(200, 1400)),
                maintenance_interval_days=30 if category in ("Pump", "Compressor", "Motor") else 90,
                last_maintenance_on=now - timedelta(days=random.randint(3, 60)),
            )
            db.add(a)
            db.flush()
            assets.append(a)
            for ch in instruments:
                label, unit, lo, hi, interval = SENSOR_META[ch]
                db.add(SensorDefinition(
                    organisation_id=org.id, asset_id=a.id, name=f"{a.asset_tag} {label}", channel=ch, unit=unit,
                    sampling_interval_s=interval, min_value=lo, max_value=hi, is_demo=True,
                ))
        db.commit()

        # ------------------------------------------------------------------
        # Telemetry: 21 days at 15-minute resolution, injected faults on 3 assets
        # ------------------------------------------------------------------
        print("Generating demonstration telemetry (this is simulated data) ...")
        batch = TelemetryBatch(
            organisation_id=org.id, data_source_id=source.id, kind="simulation", filename="demo_generator_v1",
            status="processing", is_simulated=True,
        )
        db.add(batch)
        db.flush()
        total = 0
        readings: list[SensorReading] = []
        for (_name, tag, _category, _line_code, *rest) in MACHINES:
            fault = rest[-1]
            asset = next(a for a in assets if a.asset_tag == tag)
            sensors = {s.channel: s for s in db.scalars(select(SensorDefinition).where(SensorDefinition.asset_id == asset.id)).all()}
            series = simulator.generate_series(list(sensors.keys()), hours=24 * 21, points_per_hour=4, seed=zlib.crc32(tag.encode()) % 10_000, fault=fault)
            for row in series:
                for ch, sdef in sensors.items():
                    v = row.get(ch)
                    if v is None:
                        continue
                    readings.append(SensorReading(
                        organisation_id=org.id, asset_id=asset.id, sensor_id=sdef.id, batch_id=batch.id,
                        ts=row["ts"], value=float(v), unit=sdef.unit, source="simulation", is_simulated=True,
                    ))
                    total += 1
            if len(readings) > 8000:
                db.add_all(readings)
                db.flush()
                readings = []
        if readings:
            db.add_all(readings)
        batch.rows_total = total
        batch.rows_accepted = total
        batch.quality_report = {"generator": "app/services/simulator.py", "note": "DEMONSTRATION DATA — synthetic, physically motivated"}
        batch.status = "completed"
        batch.completed_at = datetime.now(UTC)
        db.commit()
        print(f"  wrote {total} simulated readings")

        # ------------------------------------------------------------------
        # Anomaly baselines + detection via the real pipeline
        # ------------------------------------------------------------------
        from app.services import telemetry as telemetry_service

        print("Fitting per-asset baselines and running anomaly detection ...")
        for asset in assets:
            baseline = telemetry_service.fit_baseline(db, asset.id, window_hours=24 * 21)
            if baseline:
                # store baseline on each sensor for transparency
                for s in db.scalars(select(SensorDefinition).where(SensorDefinition.asset_id == asset.id)).all():
                    if s.channel in baseline.get("channels", []):
                        s.baseline = {
                            "median": baseline["median"].get(s.channel), "mad": baseline["mad"].get(s.channel),
                            "p05": baseline["p05"].get(s.channel), "p95": baseline["p95"].get(s.channel),
                            "n_samples": baseline["n_samples"], "window": "first 40% of available history",
                        }
            db.commit()
        for asset in assets:
            found = telemetry_service.run_anomaly_detection(db, asset.id, hours=24 * 20)
            if found:
                print(f"  {asset.asset_tag}: {len(found)} anomaly event(s)")

        # ------------------------------------------------------------------
        # Model registry entries from real artifacts
        # ------------------------------------------------------------------
        ensure_model_registry(db)

        profile = InspectionProfile(
            organisation_id=org.id, name="Machined metal surfaces — MSDD v1", model_key="msdd-cls-v1",
            description="Demonstration inspection profile for circular machined metal parts. 6 defect classes: Dark Spot, Fold, Oxidation, Porosity, Scratch, Stain.",
            supported_categories=["CNC Equipment", "Pump", "Bearings", "Hydraulic Equipment"],
            thresholds={"defect": None, "note": "thresholds embedded in model artifact"}, is_demo=True,
        )
        db.add(profile)
        db.flush()

        # ------------------------------------------------------------------
        # Knowledge documents — indexed through the real RAG pipeline
        # ------------------------------------------------------------------
        print("Indexing demonstration knowledge documents ...")
        from app.seed_docs import DEMO_DOCS

        ks = KnowledgeSource(organisation_id=org.id, name="Demonstration maintenance library", kind="manual", is_demo=True)
        db.add(ks)
        db.flush()
        for doc in DEMO_DOCS:
            asset_id = None
            if "CP-200" in doc["title"]:
                asset_id = next(a.id for a in assets if a.asset_tag == "MPW-PMP-001")
            elif "H-450" in doc["title"]:
                asset_id = next(a.id for a in assets if a.asset_tag == "MPW-HYD-450")
            elif "S-08" in doc["title"]:
                asset_id = next(a.id for a in assets if a.asset_tag == "MPW-CNC-008")
            try:
                rag.ingest_document(
                    db, org.id, doc["title"], doc["filename"].replace(".pdf", ".md"), doc["text"].encode(), "text/plain",
                    asset_id, ks.id, demo_user.id, is_demo=True,
                )
            except ValueError as exc:
                print(f"  skipped {doc['filename']}: {exc}")
        db.commit()

        # ------------------------------------------------------------------
        # Real inspection records from MSDD test images (real model inference)
        # ------------------------------------------------------------------
        print("Running demonstration inspections on MSDD test images ...")
        _seed_inspections(db, org, assets, profile, demo_user.id)

        # ------------------------------------------------------------------
        # Maintenance tasks from real findings
        # ------------------------------------------------------------------
        _seed_tasks(db, org, facility, assets, engineer, demo_user)

        # ------------------------------------------------------------------
        # Digital twin layout (labelled sample arrangement)
        # ------------------------------------------------------------------
        layout = DigitalTwinLayout(
            organisation_id=org.id, facility_id=facility.id, name="Port Harcourt Plant — sample arrangement (not to scale)",
            width_m=48, depth_m=30, is_default=True, is_demo=True,
        )
        db.add(layout)
        db.flush()
        positions = {
            "MPW-PMP-001": (6, 6, "cylinder"), "MPW-CNC-008": (14, 6, "machine"), "MPW-CNV-002": (22, 6, "box"),
            "MPW-BRG-001": (30, 6, "machine"), "MPW-HYD-450": (8, 20, "machine"), "MPW-MTR-012": (18, 20, "cylinder"),
            "MPW-CMP-003": (28, 20, "machine"), "MPW-FAN-007": (38, 20, "cylinder"),
        }
        for a in assets:
            x, z, shape = positions.get(a.asset_tag, (10, 10, "box"))
            db.add(DigitalTwinObject(
                organisation_id=org.id, layout_id=layout.id, asset_id=a.id, x=x, z=z, rotation_y=0,
                width=3 if shape != "cylinder" else 2, height=2, depth=2 if shape != "cylinder" else 2, shape=shape,
            ))
        db.add(Notification(
            organisation_id=org.id, user_id=None, kind="demo",
            title="Demonstration environment ready",
            body="All machines, telemetry and documents in this organisation are sample data labelled DEMO.",
            link="/",
        ))
        db.commit()
        print("\nSeed complete.")
        print(f"  demo login: {DEMO_EMAIL} / {DEMO_PASSWORD}  (plant_manager)")
        print(f"  engineer:   engineer@orbit.industrial / {DEMO_PASSWORD}")
        print(f"  inspector:  qc@orbit.industrial / {DEMO_PASSWORD}")
    finally:
        db.close()


def _seed_inspections(db, org, assets, profile, user_id) -> None:
    import cv2

    from app.services import vision as vision_service

    data_dir = ROOT / "ml" / "data" / "raw" / "msdd" / "images" / "test"
    if not data_dir.exists():
        print("  MSDD test images not present — skipping inspections (run `make data` first).")
        return
    try:
        payload = vision_service.load_model("msdd-cls-v1")
    except vision_service.VisionError as exc:
        print(f"  {exc}")
        return
    images = sorted(data_dir.glob("*.jpg"))
    # Choose a spread: some defective (NG) and some OK
    ng = [p for p in images if "_NG_" in p.name][:9]
    ok = [p for p in images if "_OK_" in p.name][:4]
    chosen = ng + ok
    random.seed(11)
    machined = [a for a in assets if a.category in ("CNC Equipment", "Pump", "Bearings", "Hydraulic Equipment")]
    for i, path in enumerate(chosen):
        content = path.read_bytes()
        pil, quality = vision_service.validate_image_bytes(content, "image/jpeg")
        bgr = cv2.imread(str(path))
        overlay = vision_service.predict(payload, bgr)
        heat = overlay.pop("heatmap")
        heat_png = cv2.imencode(".png", (heat * 255).astype(np.uint8))[1].tobytes()
        asset = machined[i % len(machined)]
        insp = vision_service.save_inspection(
            db, org.id, asset, content, f"demo-{path.name}", "image/jpeg", profile.id, user_id,
            "msdd-cls-v1", overlay, quality, heat_png,
        )
        insp.created_at = datetime.now(UTC) - timedelta(hours=random.randint(2, 24 * 12))
        db.flush()
    # Human reviews on the first two
    from app.db.models import Inspection as Insp
    from app.db.models import InspectionReview

    recent = db.scalars(select(Insp).where(Insp.organisation_id == org.id).order_by(Insp.created_at.desc()).limit(3)).all()
    verdicts = ["confirmed", "rejected", "confirmed"]
    for insp, v in zip(recent, verdicts, strict=False):
        insp.status = {"confirmed": "confirmed", "rejected": "rejected"}[v]
        db.add(InspectionReview(
            organisation_id=org.id, inspection_id=insp.id, reviewer_id=user_id, verdict=v,
            notes="Demo review." if v == "confirmed" else "Demo rejection: lighting glare, safe to release part.",
        ))
    db.commit()


def _seed_tasks(db, org, facility, assets, engineer, manager) -> None:
    from app.db.models import Anomaly, Inspection

    anomalies = db.scalars(select(Anomaly).where(Anomaly.organisation_id == org.id).order_by(Anomaly.detected_at.desc()).limit(3)).all()
    inspections = db.scalars(
        select(Inspection).where(Inspection.organisation_id == org.id, Inspection.decision == "fail").limit(2)
    ).all()
    now = datetime.now(UTC)
    refs = 0
    for an in anomalies[:2]:
        asset = next(a for a in assets if a.id == an.asset_id)
        refs += 1
        t = MaintenanceTask(
            organisation_id=org.id, ref=f"MT-{refs:05d}", facility_id=facility.id, asset_id=asset.id,
            anomaly_id=an.id, title=f"Investigate {an.severity} {an.contributors[0]['channel'] if an.contributors else 'signal'} anomaly on {asset.name}",
            description=f"ORBIT flagged an anomaly (score {an.score:.2f}) at {an.detected_at.strftime('%Y-%m-%d %H:%M')} UTC. "
                        "Confirm with a manual reading before any corrective work.",
            priority="high" if an.severity in ("high", "critical") else "medium", status="acknowledged",
            assignee_id=engineer.id, due_date=now + timedelta(days=3), created_by=manager.id, is_demo=True,
            acknowledged_at=now - timedelta(hours=5),
        )
        db.add(t)
        db.flush()
        db.add(MaintenanceComment(
            organisation_id=org.id, task_id=t.id, author_id=engineer.id,
            body="Acknowledged. Scheduling a manual vibration reading during the next changeover window.",
        ))
        an.status = "acknowledged"
        an.acknowledged_by = manager.id
    for insp in inspections:
        asset = next(a for a in assets if a.id == insp.asset_id)
        refs += 1
        t = MaintenanceTask(
            organisation_id=org.id, ref=f"MT-{refs:05d}", facility_id=facility.id, asset_id=asset.id,
            inspection_id=insp.id, title=f"Quality follow-up: {insp.top_label} detected on {asset.name} output",
            description="Confirmed vision finding. Review tooling and handling for the affected batch.",
            priority="medium", status="open", assignee_id=inspector_placeholder(db, org),
            due_date=now + timedelta(days=7), created_by=manager.id, is_demo=True,
        )
        db.add(t)
    refs += 1
    db.add(MaintenanceTask(
        organisation_id=org.id, ref=f"MT-{refs:05d}", facility_id=facility.id,
        asset_id=next(a for a in assets if a.asset_tag == "MPW-FAN-007").id,
        title="Quarterly fan blade inspection and balance check", description="Scheduled preventive maintenance.",
        priority="low", status="in_progress", assignee_id=engineer.id,
        due_date=now + timedelta(days=12), created_by=manager.id, is_demo=True,
    ))
    db.commit()


def inspector_placeholder(db, org):
    u = db.scalar(select(User).where(User.email == "qc@orbit.industrial"))
    return u.id if u else None


if __name__ == "__main__":
    seed(force="--force" in sys.argv)

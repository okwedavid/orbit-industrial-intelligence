"""Telemetry ingestion, querying and anomaly orchestration."""
from __future__ import annotations

import csv
import hashlib
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import (
    Anomaly,
    Asset,
    Notification,
    SensorDefinition,
    SensorReading,
    TelemetryBatch,
)
from app.ml import anomaly as anomaly_ml

MAX_BATCH_ROWS = 50_000
REQUIRED_COLUMNS = {"asset_tag", "ts"}


class IngestionError(ValueError):
    pass


def _parse_ts(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def ingest_csv(
    db: Session,
    organisation_id: uuid.UUID,
    content: bytes,
    filename: str,
    data_source_id: uuid.UUID | None,
    kind: str = "csv",
    is_simulated: bool = False,
) -> TelemetryBatch:
    """Ingest wide-format CSV: asset_tag, ts, <channel columns...>

    Validation rules:
      * required columns present
      * unknown asset tags rejected (never silently dropped — reported)
      * timestamps parseable, not in the future (>10 min) and not older than 3 years
      * values numeric and inside the sensor's configured range when configured
      * duplicates (same sensor+ts) are skipped and counted
    """
    checksum = hashlib.sha256(content).hexdigest()
    existing = db.scalar(select(TelemetryBatch).where(TelemetryBatch.organisation_id == organisation_id, TelemetryBatch.checksum == checksum))
    batch = TelemetryBatch(
        organisation_id=organisation_id, data_source_id=data_source_id, kind=kind, filename=filename,
        checksum=checksum, status="processing", is_simulated=is_simulated,
    )
    db.add(batch)
    db.flush()
    if existing and existing.status == "completed":
        batch.status = "failed"
        batch.error_report = [{"error": "duplicate_file", "detail": f"Identical file already ingested in batch {existing.id}"}]
        db.commit()
        return batch

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        batch.status = "failed"
        batch.error_report = [{"error": "encoding", "detail": "File must be UTF-8"}]
        db.commit()
        return batch

    reader = csv.DictReader(io.StringIO(text))
    fields = set(reader.fieldnames or [])
    missing = REQUIRED_COLUMNS - fields
    if missing:
        batch.status = "failed"
        batch.error_report = [{"error": "missing_columns", "detail": f"Required: {sorted(REQUIRED_COLUMNS)}"}]
        db.commit()
        return batch

    assets = {a.asset_tag: a for a in db.scalars(select(Asset).where(Asset.organisation_id == organisation_id)).all()}
    sensors: dict[uuid.UUID, dict[str, SensorDefinition]] = {}
    for s in db.scalars(
        select(SensorDefinition).join(Asset, Asset.id == SensorDefinition.asset_id).where(Asset.organisation_id == organisation_id)
    ).all():
        sensors.setdefault(s.asset_id, {})[s.channel] = s

    rows_total = accepted = rejected = duplicates = 0
    errors: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    accepted_rows: list[dict] = []

    for line_no, row in enumerate(reader, start=2):
        rows_total += 1
        if rows_total > MAX_BATCH_ROWS:
            errors.append({"row": line_no, "error": "row_limit", "detail": f"Max {MAX_BATCH_ROWS} rows/batch"})
            break
        tag = (row.get("asset_tag") or "").strip()
        asset = assets.get(tag)
        if asset is None:
            rejected += 1
            errors.append({"row": line_no, "error": "unknown_asset", "detail": tag})
            continue
        try:
            ts = _parse_ts((row.get("ts") or "").strip())
        except ValueError:
            rejected += 1
            errors.append({"row": line_no, "error": "bad_timestamp", "detail": row.get("ts")})
            continue
        if ts > now + timedelta(minutes=10):
            rejected += 1
            errors.append({"row": line_no, "error": "future_timestamp", "detail": ts.isoformat()})
            continue
        if ts < now - timedelta(days=3 * 365):
            rejected += 1
            errors.append({"row": line_no, "error": "too_old", "detail": ts.isoformat()})
            continue
        asset_sensors = sensors.get(asset.id, {})
        parsed: list[tuple[SensorDefinition, float, str]] = []
        row_ok = True
        for ch, sdef in asset_sensors.items():
            raw = (row.get(ch) or "").strip()
            if not raw:
                continue
            try:
                val = float(raw)
            except ValueError:
                row_ok = False
                errors.append({"row": line_no, "error": "bad_value", "detail": f"{ch}={raw}"})
                continue
            if sdef.min_value is not None and val < sdef.min_value or sdef.max_value is not None and val > sdef.max_value:
                errors.append({"row": line_no, "error": "out_of_range", "detail": f"{ch}={val} not in [{sdef.min_value},{sdef.max_value}]"})
                continue
            parsed.append((sdef, val, ch))
        if not parsed or not row_ok:
            rejected += 1
            continue
        accepted_rows.append({"asset": asset, "ts": ts, "parsed": parsed})

    # Duplicate detection: fetch existing sensor+ts pairs for the covered window set
    if accepted_rows:
        ts_min = min(r["ts"] for r in accepted_rows)
        ts_max = max(r["ts"] for r in accepted_rows)
        existing_pairs = set(
            db.execute(
                select(SensorReading.sensor_id, SensorReading.ts).where(
                    SensorReading.asset_id.in_({r["asset"].id for r in accepted_rows}),
                    SensorReading.ts >= ts_min, SensorReading.ts <= ts_max,
                )
            ).all()
        )
        for r in accepted_rows:
            wrote_any = False
            for sdef, val, _ch in r["parsed"]:
                pair = (sdef.id, r["ts"])
                if pair in existing_pairs:
                    duplicates += 1
                    continue
                db.add(SensorReading(
                    organisation_id=organisation_id, asset_id=r["asset"].id, sensor_id=sdef.id, batch_id=batch.id,
                    ts=r["ts"], value=val, unit=sdef.unit, source="csv", is_simulated=is_simulated,
                ))
                existing_pairs.add(pair)
                accepted += 1
                wrote_any = True
            if wrote_any:
                pass

    batch.rows_total = rows_total
    batch.rows_accepted = accepted
    batch.rows_rejected = rejected
    batch.error_report = errors[:500]
    batch.completed_at = datetime.now(UTC)
    quality = {
        "duplicate_readings_skipped": duplicates,
        "rejected_rows": rejected,
        "rejected_pct": round(rejected / rows_total * 100, 2) if rows_total else 0,
        "channels": sorted({ch for r in accepted_rows for _, _, ch in r["parsed"]}),
        "time_range": [min((r["ts"] for r in accepted_rows), default=None).isoformat() if accepted_rows else None,
                       max((r["ts"] for r in accepted_rows), default=None).isoformat() if accepted_rows else None],
    }
    batch.quality_report = quality
    batch.status = "completed" if rejected == 0 else ("partial" if accepted > 0 else "failed")
    db.commit()
    return batch


def sensor_window(db: Session, asset_id: uuid.UUID, hours: int = 72) -> dict[str, list[dict]]:
    since = datetime.now(UTC) - timedelta(hours=hours)
    rows = db.execute(
        select(SensorReading.sensor_id, SensorDefinition.channel, SensorDefinition.unit, SensorReading.ts, SensorReading.value, SensorReading.is_simulated)
        .join(SensorDefinition, SensorDefinition.id == SensorReading.sensor_id)
        .where(SensorReading.asset_id == asset_id, SensorReading.ts >= since)
        .order_by(SensorReading.ts)
    ).all()
    series: dict[str, list[dict]] = {}
    for _sid, ch, unit, ts, val, sim in rows:
        series.setdefault(ch, []).append({"ts": ts.isoformat(), "value": val, "unit": unit, "simulated": sim})
    return series


def fit_baseline(db: Session, asset_id: uuid.UUID, window_hours: int = 24 * 30) -> dict:
    """Fit per-asset baseline over the *oldest healthy-looking* segment.

    Strategy: use the first 40% of the available window (before fault injection
    in demo data) — still described honestly as "baseline window = first 40% of
    available history", which is a documented convention, not a claim of health.
    """
    import numpy as np

    since = datetime.now(UTC) - timedelta(hours=window_hours)
    rows = db.execute(
        select(SensorDefinition.channel, SensorReading.ts, SensorReading.value)
        .join(SensorDefinition, SensorDefinition.id == SensorReading.sensor_id)
        .where(SensorReading.asset_id == asset_id, SensorReading.ts >= since)
        .order_by(SensorReading.ts)
    ).all()
    by_ch: dict[str, list[float]] = {}
    for ch, _ts, val in rows:
        by_ch.setdefault(ch, []).append(val)
    if not by_ch:
        return {}
    cut = max(20, int(min(len(v) for v in by_ch.values()) * 0.4))
    window = {ch: np.asarray(v[:cut], dtype=float) for ch, v in by_ch.items()}
    baseline, _forest = anomaly_ml.fit_baseline_and_forest(window)
    return baseline.to_dict()


def run_anomaly_detection(db: Session, asset_id: uuid.UUID, hours: int = 72, persist: bool = True) -> list[dict]:
    import numpy as np

    asset = db.get(Asset, asset_id)
    if asset is None:
        return []
    since = datetime.now(UTC) - timedelta(hours=hours)
    rows = db.execute(
        select(SensorDefinition.id, SensorDefinition.channel, SensorReading.ts, SensorReading.value, SensorReading.is_simulated)
        .join(SensorDefinition, SensorDefinition.id == SensorReading.sensor_id)
        .where(SensorReading.asset_id == asset_id, SensorReading.ts >= since)
        .order_by(SensorReading.ts)
    ).all()
    if not rows:
        return []
    # Build aligned windows per channel by timestamp index
    ts_index: dict[datetime, dict[str, float]] = {}
    sim_flags = {}
    for _sid, ch, ts, val, sim in rows:
        ts_index.setdefault(ts, {})[ch] = val
        sim_flags[ts] = sim_flags.get(ts, False) or sim
    timestamps = sorted(ts_index.keys())
    channels = sorted({ch for _sid, ch, *_ in rows})

    # Fit baseline on first 40% of window, then score the remaining points.
    cut = max(20, int(len(timestamps) * 0.4))
    baseline_data = {
        ch: np.asarray([ts_index[t].get(ch, np.nan) for t in timestamps[:cut]], dtype=float) for ch in channels
    }
    baseline, forest = anomaly_ml.fit_baseline_and_forest(baseline_data)
    if not baseline.channels:
        return []
    thresholds = tuple(float(x) for x in settings.anomaly_score_thresholds.split(","))

    results: list[dict] = []
    prev_flag = False  # require 2 consecutive high/critical windows (debounce single-sample spikes)
    for i in range(cut, len(timestamps)):
        t = timestamps[i]
        window = {}
        for ch in baseline.channels:
            vals = [ts_index[timestamps[j]].get(ch) for j in range(max(0, i - 11), i + 1)]
            vals = [v for v in vals if v is not None]
            if vals:
                window[ch] = np.asarray(vals, dtype=float)
        scored = anomaly_ml.score_window(window, baseline, forest, thresholds)
        alerting = scored["severity"] in ("high", "critical")
        if alerting:
            results.append({"ts": t, "is_simulated": sim_flags.get(t, False), **scored, "sustained": prev_flag})
        prev_flag = alerting

    model_row = _anomaly_model_row(db)
    # Collapse consecutive flagged windows into anomaly *events* (min 2h gap to be actionable)
    events: list[dict] = []
    for r in results:
        if events and (r["ts"] - events[-1]["end_ts"]).total_seconds() <= 3600 * 3:
            events[-1]["end_ts"] = r["ts"]
            events[-1]["peak_score"] = max(events[-1]["peak_score"], r["score"])
            if anomaly_ml.SEVERITY_ORDER[r["severity"]] > anomaly_ml.SEVERITY_ORDER[events[-1]["severity"]]:
                events[-1]["severity"] = r["severity"]
                events[-1]["contributors"] = r["contributors"]
            events[-1]["samples"] += 1
        else:
            events.append({
                "start_ts": r["ts"], "end_ts": r["ts"], "peak_score": r["score"], "severity": r["severity"],
                "contributors": r["contributors"], "samples": 1, "is_simulated": r["is_simulated"],
                "observed": r.get("observed"), "expected_range": r.get("expected_range"),
                "quality": r.get("quality", "good"),
            })
    out = []
    for e in events:
        # Require a sustained excursion (>=2 consecutive alerting windows) or a critical peak
        if e["samples"] < 2 and e["severity"] != "critical":
            continue
        payload = {
            "asset_id": str(asset_id),
            "detected_at": e["start_ts"].isoformat(),
            "window": [e["start_ts"].isoformat(), e["end_ts"].isoformat()],
            "score": e["peak_score"],
            "severity": e["severity"],
            "contributors": e["contributors"],
            "samples": e["samples"],
            "is_simulated": e["is_simulated"],
            "model": f"{model_row.key}@{model_row.version}" if model_row else "orbit-anomaly-v1@1.0",
        }
        out.append(payload)
        if persist:
            dup = db.scalar(
                select(Anomaly).where(
                    Anomaly.asset_id == asset_id, Anomaly.detected_at == e["start_ts"], Anomaly.status != "dismissed"
                )
            )
            if dup is None:
                a = Anomaly(
                    organisation_id=asset.organisation_id, asset_id=asset_id, detected_at=e["start_ts"],
                    window_start=e["start_ts"], window_end=e["end_ts"],
                    observed_value=e.get("observed"), expected_range=e.get("expected_range"),
                    score=e["peak_score"], severity=e["severity"], status="open",
                    contributors=e["contributors"],
                    model_key=model_row.key if model_row else "orbit-anomaly-v1",
                    model_version=model_row.version if model_row else "1.0",
                    data_quality=e.get("quality", "good"),
                    recommended_action=(
                        "Inspect the leading contributing sensor channel; confirm with a manual reading and "
                        "raise a maintenance task if the deviation is verified."
                    ),
                    limitations=(
                        "Anomaly score measures deviation from this asset's baseline window; it is not a failure "
                        "probability or an RUL estimate."
                    ),
                    is_simulated_data=e["is_simulated"],
                )
                db.add(a)
                db.flush()
                db.add(Notification(
                    organisation_id=asset.organisation_id, user_id=None, kind="anomaly",
                    title=f"{e['severity'].title()} anomaly on {asset.name}",
                    body=f"Anomaly score {e['peak_score']:.2f} — leading signal: {e['contributors'][0]['channel'] if e['contributors'] else 'n/a'}",
                    link="/anomalies",
                ))
    if persist:
        db.commit()
    return out


def _anomaly_model_row(db: Session):
    from app.db.models import ModelRegistry

    return db.scalar(select(ModelRegistry).where(ModelRegistry.key == "orbit-anomaly-v1").order_by(ModelRegistry.version.desc()))

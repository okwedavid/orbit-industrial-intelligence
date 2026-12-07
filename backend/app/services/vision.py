"""ORBIT Vision — inference service and inspection orchestration."""
from __future__ import annotations

import hashlib
import io
import time
import uuid
from pathlib import Path
from threading import Lock
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Asset, Inspection, InspectionImage, InspectionPrediction, ModelRegistry
from app.ml.vision_features import extract_tiles, heatmap_to_boxes, image_global_features, tiles_to_heatmap

_ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp"}
_MAX_DIM = 6000
_MIN_DIM = 128

_models: dict[str, Any] = {}
_lock = Lock()


class VisionError(ValueError):
    pass


def load_model(model_key: str = None) -> dict:
    key = model_key or settings.vision_model_key
    with _lock:
        if key in _models:
            return _models[key]
        path = Path(settings.ml_artifacts_dir) / "vision" / f"{key}.joblib"
        if not path.exists():
            raise VisionError(
                f"Vision model '{key}' is not installed on this deployment. "
                "Train it with `make train` or provide the artifact at ml/artifacts/vision/."
            )
        import joblib

        payload = joblib.load(path)
        _models[key] = payload
        return payload


def validate_image_bytes(content: bytes, declared_mime: str | None) -> tuple[Any, dict]:
    import numpy as np
    from PIL import Image, UnidentifiedImageError

    if len(content) == 0:
        raise VisionError("Empty file")
    if len(content) > settings.max_upload_image_mb * 1024 * 1024:
        raise VisionError(f"Image exceeds {settings.max_upload_image_mb} MB limit")
    try:
        img = Image.open(io.BytesIO(content))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise VisionError("File is not a valid image (JPEG/PNG/WebP)") from exc
    if img.format not in ("JPEG", "PNG", "WEBP"):
        raise VisionError(f"Unsupported image format: {img.format}")
    if declared_mime and declared_mime not in _ALLOWED_MIME:
        raise VisionError(f"Unsupported content type: {declared_mime}")
    w, h = img.size
    if max(w, h) > _MAX_DIM:
        raise VisionError(f"Image too large ({w}x{h}); max {_MAX_DIM}px per side")
    if min(w, h) < _MIN_DIM:
        raise VisionError(f"Image too small ({w}x{h}); min {_MIN_DIM}px per side")

    # quality / metadata checks reported to the reviewer, never silently ignored
    arr = np.asarray(img.convert("L"), dtype=np.float32)
    mean, std = float(arr.mean()), float(arr.std())
    meta = {
        "width": w, "height": h, "format": img.format,
        "mean_brightness": round(mean, 1), "contrast_std": round(std, 1),
        "checks": {
            "not_blank": std > 4.0,
            "well_exposed": 25 <= mean <= 235,
            "min_resolution": min(w, h) >= _MIN_DIM,
        },
        "warnings": [],
    }
    if std <= 4.0:
        meta["warnings"].append("Image appears blank or featureless; result may be unreliable.")
    if not (25 <= mean <= 235):
        meta["warnings"].append("Exposure outside expected range; consider recapture under consistent lighting.")
    return img, meta


def predict(model_payload: dict, bgr) -> dict:
    """Runs both stages and produces the full structured overlay."""
    import numpy as np

    tile_model = model_payload["tile_model"]
    type_model = model_payload["type_model"]
    scaler = model_payload["scaler"]
    classes = model_payload["classes"]
    thr_defect = model_payload["thresholds"]["defect"]
    thr_tile = model_payload["thresholds"]["tile"]

    t0 = time.perf_counter()
    tiles = extract_tiles(bgr)
    tile_scores = tile_model.predict_proba(tiles)[:, 1]
    global_feats = image_global_features(bgr, tile_scores)
    probs = type_model.predict_proba(scaler.transform(global_feats.reshape(1, -1)))[0]
    defect_score = float(1.0 - probs[0])
    type_idx = int(np.argmax(probs))
    h, w = bgr.shape[:2]
    heat = tiles_to_heatmap(tile_scores, h, w)
    boxes = heatmap_to_boxes(heat, threshold=thr_tile, min_area=max(300, int(h * w * 0.002)), max_boxes=8)
    ms = (time.perf_counter() - t0) * 1000

    decision = "fail" if defect_score >= thr_defect + 0.18 else "review" if defect_score >= thr_defect - 0.10 else "pass"
    if classes[type_idx] == "normal" and defect_score < thr_defect:
        decision = "pass"
    severity = None
    if decision == "fail":
        severity = "critical" if defect_score >= 0.9 else "high" if defect_score >= 0.8 else "medium"
    elif decision == "review":
        severity = "low"

    scored_tiles = [
        {"gx": i % 8, "gy": i // 8, "score": round(float(s), 4)} for i, s in enumerate(tile_scores)
    ]
    return {
        "decision": decision,
        "defect_score": round(defect_score, 4),
        "top_label": classes[type_idx],
        "type_confidence": round(float(probs[type_idx]), 4),
        "class_probs": {c: round(float(p), 4) for c, p in zip(classes, probs, strict=False)},
        "defect_boxes": boxes,
        "heatmap_grid": scored_tiles,
        "defect_count": len(boxes),
        "severity": severity,
        "inference_ms": round(ms, 1),
        "thresholds": {"defect": thr_defect, "tile": thr_tile},
        "model_version": "1.0",
        "feature_version": model_payload.get("feature_version", "v1"),
        "heatmap": heat,
    }


def save_inspection(
    db: Session,
    organisation_id: uuid.UUID,
    asset: Asset,
    image_bytes: bytes,
    filename: str,
    mime: str,
    profile_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    model_key: str,
    overlay: dict,
    quality_meta: dict,
    heatmap_png: bytes,
    override: dict | None = None,
) -> Inspection:
    checksum = hashlib.sha256(image_bytes).hexdigest()
    img_dir = Path(settings.storage_root) / "inspections" / str(organisation_id)
    img_dir.mkdir(parents=True, exist_ok=True)
    heat_dir = Path(settings.storage_root) / "heatmaps" / str(organisation_id)
    heat_dir.mkdir(parents=True, exist_ok=True)

    image_id = uuid.uuid4()
    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(quality_meta.get("format", "JPEG"), "jpg")
    image_path = img_dir / f"{image_id}.{ext}"
    image_path.write_bytes(image_bytes)
    heat_path = heat_dir / f"{image_id}.png"
    heat_path.write_bytes(heatmap_png)

    img_row = InspectionImage(
        organisation_id=organisation_id, asset_id=asset.id, storage_path=str(image_path),
        original_filename=filename, checksum=checksum, mime_type=mime,
        width=quality_meta["width"], height=quality_meta["height"], bytes=len(image_bytes),
        source="upload", is_demo=asset.is_demo, uploaded_by=user_id,
    )
    db.add(img_row)
    db.flush()

    model_row = db.query(ModelRegistry).filter(ModelRegistry.key == model_key).order_by(ModelRegistry.version.desc()).first()
    insp = Inspection(
        organisation_id=organisation_id, asset_id=asset.id, profile_id=profile_id, image_id=img_row.id,
        model_key=model_key, model_version=model_row.version if model_row else "1.0",
        decision=overlay["decision"], top_label=overlay["top_label"], top_score=overlay["defect_score"],
        defect_count=overlay["defect_count"], inference_ms=overlay["inference_ms"], severity=overlay["severity"],
        heatmap_path=str(heat_path),
        overlay={
            "class_probs": overlay["class_probs"],
            "type_confidence": overlay["type_confidence"],
            "thresholds": overlay["thresholds"],
            "heatmap_grid": overlay["heatmap_grid"],
            "feature_version": overlay["feature_version"],
        },
        data_quality={**quality_meta, **({"unsupported_reason": override["reason"]} if override else {})},
        status="open",
        created_by=user_id,
    )
    if override:
        # Honest unsupported record: no scores, no labels, no invented metrics.
        insp.decision = "unsupported"
        insp.top_label = None
        insp.top_score = None
        insp.defect_count = 0
        insp.inference_ms = None
        insp.severity = "low"
        insp.overlay = {"unsupported": True, "reason": override["reason"]}
        insp.heatmap_path = None
    db.add(insp)
    db.flush()

    for b in overlay["defect_boxes"]:
        db.add(InspectionPrediction(
            organisation_id=organisation_id, inspection_id=insp.id, label=overlay["top_label"],
            confidence=b["score"], bbox=b["bbox"], area_fraction=b["area_fraction"],
            is_defect=True,
        ))
    db.commit()
    return insp

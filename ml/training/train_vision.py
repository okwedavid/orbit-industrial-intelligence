"""Train ORBIT vision baseline on MSDD.

Two-stage design (all trained on the TRAIN split only):
  Stage 1 — tile classifier: HistGradientBoosting on 64x64 patch descriptors,
            labels from ground-truth polygon coverage of each tile.
  Stage 2 — defect typing: multinomial LogisticRegression over
            [tile score aggregates + global colour/texture] -> {normal, 6 classes}.

Outputs:
  ml/artifacts/vision/msdd-cls-v1.joblib
  ml/artifacts/vision/msdd-cls-v1.metrics.json
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import cv2
from app.ml.vision_features import (
    FEATURE_VERSION,
    GRID,
    TILE,
    extract_tiles,
    image_global_features,
)
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

from ml.training.vision_dataset import CLASSES, load_split, polygon_to_mask

DATA = ROOT / "ml/data/raw/msdd"
OUT = ROOT / "ml/artifacts/vision"
SEED = 42
TILE_COVER = 0.35  # polygon coverage fraction above which a tile is a positive



CACHE = ROOT / "ml/data/cache"
def _cached(name, fn):
    import numpy as np
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{name}.npz"
    if f.exists():
        d = np.load(f)
        return d["X"], d["y"]
    X, y = fn()
    np.savez_compressed(f, X=X, y=y)
    return X, y

def image_label(sample) -> int:
    """Image-level class = class with the largest total polygon area, else 0 (normal)."""
    if not sample.polygons:
        return 0
    areas = Counter()
    for cls, pts in sample.polygons:
        arr = np.array(pts)
        x, y = arr[:, 0], arr[:, 1]
        area = 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))
        areas[cls] += area
    return int(areas.most_common(1)[0][0]) + 1  # shift: 0 = normal


def build_tile_set(samples, limit: int | None = None):
    X, y = [], []
    for idx, s in enumerate(samples if limit is None else samples[:limit]):
        img = cv2.imread(str(s.image_path))
        if img is None:
            continue
        h, w = img.shape[:2]
        mask = polygon_to_mask(s.polygons, size=512) if s.polygons else np.zeros((512, 512), np.uint8)
        feats = extract_tiles(img)
        th, tw = h // GRID, w // GRID
        for gy in range(GRID):
            for gx in range(GRID):
                cov = mask[gy * th:(gy + 1) * th, gx * tw:(gx + 1) * tw].mean()
                X.append(feats[gy * GRID + gx])
                y.append(1 if cov >= TILE_COVER else 0)
    return np.vstack(X), np.asarray(y)


def build_image_set(samples, tile_model):
    X, y = [], []
    for s in samples:
        img = cv2.imread(str(s.image_path))
        if img is None:
            continue
        tf = extract_tiles(img)
        scores = tile_model.predict_proba(tf)[:, 1]
        X.append(image_global_features(img, scores))
        y.append(image_label(s))
    return np.vstack(X), np.asarray(y)


def tile_score_map(tile_model, img):
    tf = extract_tiles(img)
    return tile_model.predict_proba(tf)[:, 1]


def prf(y_true, y_pred):
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
    return {"precision": round(float(p), 4), "recall": round(float(r), 4), "f1": round(float(f), 4)}


def localization_metrics(samples, tile_model, threshold=0.6):
    """For defective test images: is a high-score tile inside a true defect polygon?"""
    hits, total, img_hits = 0, 0, 0
    for s in samples:
        if not s.polygons:
            continue
        img = cv2.imread(str(s.image_path))
        if img is None:
            continue
        scores = tile_score_map(tile_model, img).reshape(GRID, GRID)
        gt = polygon_to_mask(s.polygons, size=512)
        th, tw = 512 // GRID, 512 // GRID
        gt_tiles = {(gy, gx) for gy in range(GRID) for gx in range(GRID) if gt[gy * th:(gy + 1) * th, gx * tw:(gx + 1) * tw].mean() > 0.1}
        pred_tiles = {(gy, gx) for gy in range(GRID) for gx in range(GRID) if scores[gy, gx] >= threshold}
        total += len(gt_tiles)
        hits += len(gt_tiles & pred_tiles)
        img_hits += 1 if len(gt_tiles & pred_tiles) > 0 else 0
        s._pred_tiles = pred_tiles  # cache for extra metrics
    recall = hits / total if total else 0.0
    img_rate = img_hits / max(1, sum(1 for s in samples if s.polygons))
    # tile-level IoU averaged over images with predictions
    ious = []
    for s in samples:
        gt = polygon_to_mask(s.polygons, size=512) if s.polygons else None
        if gt is None:
            continue
        th, tw = 512 // GRID, 512 // GRID
        gt_tiles = {(gy, gx) for gy in range(GRID) for gx in range(GRID) if gt[gy * th:(gy + 1) * th, gx * tw:(gx + 1) * tw].mean() > 0.1}
        pt = getattr(s, "_pred_tiles", set())
        union = gt_tiles | pt
        if union:
            ious.append(len(gt_tiles & pt) / len(union))
    return {
        "defect_tile_recall": round(recall, 4),
        "image_localisation_hit_rate": round(img_rate, 4),
        "mean_tile_iou": round(float(np.mean(ious)) if ious else 0.0, 4),
        "note": f"tile-level ({TILE}px) localisation against polygon ground truth at threshold {threshold}",
    }


def main():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    train = load_split(DATA, "train")
    val = load_split(DATA, "val")
    test = load_split(DATA, "test")
    print(f"train={len(train)} val={len(val)} test={len(test)}")

    print("extracting tile features (train) ...")
    Xt, yt = _cached("tiles_train", lambda: build_tile_set(train))
    print(f"  tiles={len(yt)} positives={yt.sum()} ({yt.mean():.2%})")
    Xv, yv = _cached("tiles_val", lambda: build_tile_set(val))

    tile_model = HistGradientBoostingClassifier(
        max_iter=180, learning_rate=0.08, max_depth=None, max_leaf_nodes=31,
        min_samples_leaf=40, l2_regularization=1.0, random_state=SEED, early_stopping=False,
    )
    print("training tile classifier ...")
    tile_model.fit(Xt, yt)
    tile_auc_val = roc_auc_score(yv, tile_model.predict_proba(Xv)[:, 1])
    print(f"  tile AUROC (val) = {tile_auc_val:.4f}")

    print("building image-level features ...")
    Xi, yi = build_image_set(train, tile_model)
    Xiv, yiv = build_image_set(val, tile_model)
    Xit, yit = build_image_set(test, tile_model)

    scaler = StandardScaler().fit(Xi)
    type_model = LogisticRegression(max_iter=2000, C=0.5, class_weight="balanced", random_state=SEED)
    type_model.fit(scaler.transform(Xi), yi)

    def image_scores(Xraw):
        probs = type_model.predict_proba(scaler.transform(Xraw))
        defect = 1.0 - probs[:, 0]
        return probs, defect

    _probs_v, score_v = image_scores(Xiv)
    yb_v = (yiv > 0).astype(int)
    auc_v = roc_auc_score(yb_v, score_v)
    # Tune decision threshold on val for best F1
    best = {"thr": 0.5, "f1": -1}
    for thr in np.linspace(0.2, 0.9, 71):
        pred = (score_v >= thr).astype(int)
        f1 = f1_score(yb_v, pred)
        if f1 > best["f1"]:
            best = {"thr": float(thr), "f1": float(f1)}
    thr = best["thr"]
    print(f"  image AUROC (val)={auc_v:.4f} tuned threshold={thr:.2f} F1={best['f1']:.4f}")

    # ---- Test evaluation (threshold frozen from validation) ----
    probs_t, score_t = image_scores(Xit)
    yb_t = (yit > 0).astype(int)
    auc_t = roc_auc_score(yb_t, score_t)
    ap_t = average_precision_score(yb_t, score_t)
    pred_t = (score_t >= thr).astype(int)
    binary = prf(yb_t, pred_t)
    # defect typing: on images where both GT and prediction are defective
    typed = (yb_t == 1) & (pred_t == 1)
    type_acc = float((probs_t[typed].argmax(1) == yit[typed]).mean()) if typed.sum() else 0.0
    per_class = {}
    for k, name in enumerate(CLASSES, start=1):
        p, r, f, _ = precision_recall_fscore_support((yit == k).astype(int), (probs_t.argmax(1) == k).astype(int), average="binary", zero_division=0)
        per_class[name] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4), "support": int((yit == k).sum())}
    cm = confusion_matrix(yit, probs_t.argmax(1), labels=list(range(7))).tolist()

    Xtt, ytt = _cached("tiles_test", lambda: build_tile_set(test))
    tile_auc_test = roc_auc_score(ytt, tile_model.predict_proba(Xtt)[:, 1])
    loc = localization_metrics(test, tile_model)

    # latency + size
    sample_img = cv2.imread(str(test[0].image_path))
    lat = []
    for _ in range(20):
        a = time.perf_counter()
        tf = extract_tiles(sample_img)
        s = tile_model.predict_proba(tf)[:, 1]
        image_global_features(sample_img, s)
        lat.append((time.perf_counter() - a) * 1000)

    artifact = OUT / "msdd-cls-v1.joblib"
    joblib.dump({
        "tile_model": tile_model,
        "type_model": type_model,
        "scaler": scaler,
        "classes": ["normal", *CLASSES],
        "thresholds": {"defect": thr, "tile": 0.6},
        "feature_version": FEATURE_VERSION,
        "trained_at": datetime.now(UTC).isoformat(),
    }, artifact, compress=3)
    size_mb = artifact.stat().st_size / 1e6
    checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()

    metrics = {
        "model": "msdd-cls-v1",
        "task": "image_defect_detection_and_typing_with_tile_localisation",
        "dataset": {
            "name": "MSDD metal surface defect (cleaned re-split)",
            "hf_source": "rltjr/metal-surface-defect-v1",
            "licence": "CC-BY-4.0 (per dataset card; derived from MSDD-Prompt-Learning)",
            "split_policy": "by physical part (verified: 0 overlapping parts)",
            "counts": {"train": len(train), "val": len(val), "test": len(test)},
            "classes": CLASSES,
        },
        "method": {
            "stage1": "HistGradientBoosting tile classifier, 64x64 tiles on 8x8 grid, polygon-coverage labels",
            "stage2": "multinomial LogisticRegression on tile-score aggregates + global colour/texture",
            "threshold_policy": "defect threshold tuned on validation split, frozen for test",
            "tile_coverage_positive": TILE_COVER,
        },
        "validation": {"image_auroc": round(float(auc_v), 4), "tuned_threshold": thr},
        "test": {
            "image_auroc": round(float(auc_t), 4),
            "average_precision": round(float(ap_t), 4),
            "decision": binary,
            "confusion_matrix_labels": ["normal", *CLASSES],
            "confusion_matrix": cm,
            "defect_type_accuracy_given_detected": round(type_acc, 4),
            "per_class_typing": per_class,
            "tile_auroc": round(float(tile_auc_test), 4),
            "localisation": loc,
        },
        "performance": {
            "inference_ms_mean_cpu": round(float(np.mean(lat)), 2),
            "inference_ms_p95_cpu": round(float(np.percentile(lat, 95)), 2),
            "artifact_size_mb": round(size_mb, 2),
            "artifact_sha256": checksum,
            "hardware": f"{platform.processor() or 'x86_64'} | {platform.platform()} | CPU-only (no GPU)",
        },
        "limitations": [
            "Trained on circular machined metal parts under controlled lighting; not validated on other materials, lighting or camera setups.",
            "Localisation is tile-level (~64 px) from polygon coverage, not pixel-accurate instance segmentation.",
            "Class balance and defect appearance differ from any specific customer line; recalibration with customer data is required before production use in a new domain.",
            "Scores are model confidences, not calibrated probabilities of scrap.",
        ],
    }
    (OUT / "msdd-cls-v1.metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics["test"]["decision"], indent=2))
    print(f"AUROC test={auc_t:.4f} | type acc={type_acc:.3f} | artifact={size_mb:.1f}MB | {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()

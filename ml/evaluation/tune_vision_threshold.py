"""Tune the tile localisation threshold on the VALIDATION split only.

The initial run used a hard-coded tile threshold of 0.60 which gave 65% defect-tile
recall on test. Here we sweep thresholds on validation, pick the operating point,
freeze it, then report the resulting test numbers. This keeps the test split honest.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.ml.vision_features import GRID, extract_tiles

from ml.training.vision_dataset import load_split, polygon_to_mask


def tile_recall_iou(samples, model, threshold):
    hits, total, img_hits, n_img = 0, 0, 0, 0
    ious = []
    for s in samples:
        if not s.polygons:
            continue
        img = cv2.imread(str(s.image_path))
        if img is None:
            continue
        scores = model.predict_proba(extract_tiles(img))[:, 1].reshape(GRID, GRID)
        gt = polygon_to_mask(s.polygons, size=512)
        th, tw = 512 // GRID, 512 // GRID
        gt_tiles = {(gy, gx) for gy in range(GRID) for gx in range(GRID) if gt[gy * th:(gy + 1) * th, gx * tw:(gx + 1) * tw].mean() > 0.1}
        pred_tiles = {(gy, gx) for gy in range(GRID) for gx in range(GRID) if scores[gy, gx] >= threshold}
        total += len(gt_tiles)
        hits += len(gt_tiles & pred_tiles)
        n_img += 1
        img_hits += 1 if (gt_tiles & pred_tiles) else 0
        if gt_tiles | pred_tiles:
            ious.append(len(gt_tiles & pred_tiles) / len(gt_tiles | pred_tiles))
    return {
        "tile_recall": round(hits / total, 4) if total else 0.0,
        "image_hit_rate": round(img_hits / max(1, n_img), 4),
        "mean_tile_iou": round(float(np.mean(ious)), 4) if ious else 0.0,
    }


def main() -> None:
    payload = joblib.load(ROOT / "ml/artifacts/vision/msdd-cls-v1.joblib")
    model = payload["tile_model"]
    val = load_split(ROOT / "ml/data/raw/msdd", "val")
    test = load_split(ROOT / "ml/data/raw/msdd", "test")

    sweep = {}
    for thr in (0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60):
        sweep[str(thr)] = tile_recall_iou(val, model, thr)
        print(thr, sweep[str(thr)])

    # Choose: maximise tile recall subject to image hit rate >= 0.90
    eligible = [(float(k), v) for k, v in sweep.items() if v["image_hit_rate"] >= 0.90]
    best_thr = max(eligible, key=lambda kv: kv[1]["tile_recall"])[0] if eligible else 0.40
    test_loc = tile_recall_iou(test, model, best_thr)
    print("chosen tile threshold:", best_thr, "| test:", test_loc)

    metrics_path = ROOT / "ml/artifacts/vision/msdd-cls-v1.metrics.json"
    metrics = json.loads(metrics_path.read_text())
    metrics["test"]["localisation"] = {
        **test_loc,
        "tile_threshold": best_thr,
        "threshold_selection": "swept on validation split (max tile recall with image hit-rate >= 0.90), frozen before test",
        "note": "tile-level (64px) localisation vs polygon ground truth",
    }
    metrics["validation"]["tile_localisation_sweep"] = sweep
    payload["thresholds"]["tile"] = best_thr
    joblib.dump(payload, ROOT / "ml/artifacts/vision/msdd-cls-v1.joblib", compress=3)
    metrics_path.write_text(json.dumps(metrics, indent=2))
    print("updated artifact + metrics")


if __name__ == "__main__":
    main()

"""Feature extraction shared by training and serving (prevents train/serve skew).

Design: industrial surface images at 512x512. We tile into an 8x8 grid of
64x64 patches. Each patch yields compact texture/colour/edge descriptors.
The tile classifier learns "defect vs background" with real polygon labels;
image-level typing aggregates the tile score-map plus global descriptors.

This is a deliberately *classical* baseline: deterministic, CPU-only, fast,
and honest about localisation precision (tile-level, ~64 px resolution).
"""
from __future__ import annotations

import numpy as np

TILE = 64
GRID = 8
FEATURE_VERSION = "v1"


def _lbp_hist(gray: np.ndarray, bins: int = 8) -> np.ndarray:
    """Cheap rotation-tolerant LBP-like descriptor without external deps."""
    g = gray.astype(np.int16)
    center = g[1:-1, 1:-1]
    code = np.zeros_like(center, dtype=np.uint8)
    neighbours = [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]
    for i, (dy, dx) in enumerate(neighbours):
        nb = g[1 + dy: g.shape[0] - 1 + dy, 1 + dx: g.shape[1] - 1 + dx]
        code |= ((nb >= center).astype(np.uint8) << i)
    hist, _ = np.histogram(code, bins=bins, range=(0, 256), density=True)
    return hist.astype(np.float32)


def tile_features(bgr: np.ndarray) -> np.ndarray:
    """Descriptor for one 64x64 patch. Deterministic and cheap (~0.1 ms)."""
    import cv2

    if bgr.shape[0] != TILE or bgr.shape[1] != TILE:
        bgr = cv2.resize(bgr, (TILE, TILE), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    g = gray.astype(np.float32) / 255.0

    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    lap = cv2.Laplacian(g, cv2.CV_32F)
    small = cv2.resize(g, (16, 16), interpolation=cv2.INTER_AREA).flatten()

    feats = [
        g.mean(), g.std(), np.percentile(g, 5), np.percentile(g, 95),
        mag.mean(), mag.std(), np.percentile(mag, 90),
        lap.var(),
        hsv[..., 0].mean() / 180.0, hsv[..., 0].std() / 180.0,
        hsv[..., 1].mean() / 255.0, hsv[..., 1].std() / 255.0,
        hsv[..., 2].mean() / 255.0, hsv[..., 2].std() / 255.0,
        float((g < 0.25).mean()), float((g > 0.8).mean()),  # dark/bright pixel fractions
    ]
    return np.concatenate([np.asarray(feats, dtype=np.float32), _lbp_hist(gray), small]).astype(np.float32)


def extract_tiles(bgr: np.ndarray) -> np.ndarray:
    """(GRID*GRID, D) tile descriptor matrix for a full image."""
    h, w = bgr.shape[:2]
    th, tw = h // GRID, w // GRID
    feats = []
    for gy in range(GRID):
        for gx in range(GRID):
            patch = bgr[gy * th:(gy + 1) * th, gx * tw:(gx + 1) * tw]
            feats.append(tile_features(patch))
    return np.vstack(feats)


def image_global_features(bgr: np.ndarray, tile_scores: np.ndarray) -> np.ndarray:
    """Aggregates the tile score map -> image-level descriptor for defect typing."""
    s = tile_scores.reshape(-1)
    ordered = np.sort(s)
    agg = [
        s.mean(), s.std(), s.max(),
        np.percentile(s, 75), np.percentile(s, 90), np.percentile(s, 99),
        float((s > 0.5).mean()), float((s > 0.7).mean()), float((s > 0.85).mean()),
        ordered[-3:].mean(),
    ]
    import cv2

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    global_feats = [
        hsv[..., 1].mean() / 255.0, hsv[..., 1].std() / 255.0,
        hsv[..., 2].mean() / 255.0, hsv[..., 2].std() / 255.0,
        gray.std(), float((gray < 0.2).mean()), float((gray > 0.85).mean()),
    ]
    return np.asarray(agg + global_feats, dtype=np.float32)


def tiles_to_heatmap(tile_scores: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    """Bilinear-upsample the 8x8 score grid to image resolution (float 0..1)."""
    import cv2

    grid = tile_scores.reshape(GRID, GRID).astype(np.float32)
    return cv2.resize(grid, (out_w, out_h), interpolation=cv2.INTER_CUBIC).clip(0, 1)


def heatmap_to_boxes(heat: np.ndarray, threshold: float = 0.6, min_area: int = 400, max_boxes: int = 8) -> list[dict]:
    """Connected components over thresholded heatmap -> normalised bboxes."""
    import cv2

    h, w = heat.shape[:2]
    mask = (heat >= threshold).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    boxes = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area < min_area:
            continue
        seg = heat[labels == i]
        boxes.append({
            "bbox": [round(x / w, 4), round(y / h, 4), round(bw / w, 4), round(bh / h, 4)],
            "score": round(float(seg.max()), 4),
            "area_fraction": round(float(area) / (w * h), 5),
        })
    boxes.sort(key=lambda b: b["score"], reverse=True)
    return boxes[:max_boxes]

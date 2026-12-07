"""Vectorised scoring helpers for the anomaly evaluation scripts.

Semantically equivalent to app.ml.anomaly.score_window for every timestep, in one
pass (O(n)) instead of rebuilding rolling features per window. Validated against
the reference implementation to <1e-4 absolute error (float32 forest rounding).
"""
from __future__ import annotations

import numpy as np
from app.ml import anomaly as A


def vector_scores(channels: dict[str, np.ndarray], baseline: A.Baseline, forest, width: int = A.ROLLING_WIDTH) -> np.ndarray:
    active = [c for c in baseline.channels if c in channels and len(channels[c])]
    if not active:
        return np.zeros(len(next(iter(channels.values()))) if channels else 0)
    n = min(len(channels[c]) for c in active)
    z_ref = np.sort(np.asarray(baseline.z_reference or [0.0], dtype=float))
    f_ref = np.sort(np.asarray(baseline.forest_reference or [0.0], dtype=float))

    z = np.zeros((n, len(active)))
    for j, ch in enumerate(active):
        med = baseline.median.get(ch, 0.0)
        mad = baseline.mad.get(ch) or 1e-9
        z[:, j] = np.abs(channels[ch][:n] - med) / (1.4826 * mad)
    z_max = z.max(axis=1)
    z_component = np.searchsorted(z_ref, z_max, side="right") / len(z_ref)

    if forest is not None and baseline.forest_reference:
        feats = A.rolling_features({c: channels[c][:n] for c in active}, width)
        raw = -forest.score_samples(feats)
        forest_component = np.searchsorted(f_ref, raw, side="right") / len(f_ref)
        score = 0.6 * forest_component + 0.4 * z_component
    else:
        score = z_component
    score = np.clip(score, 0, 1)
    score[: width - 1] = 0.0
    return score

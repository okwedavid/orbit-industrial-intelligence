"""Anomaly scorer invariants — the core numerical contract of the Predict module.

These guard the bugs that were actually hit during development:
  * forest-saturation (every baseline window scoring ~1.0)
  * healthy vs faulty separation collapsing
  * the fast vectorised path drifting from the per-window path
"""
from __future__ import annotations

import numpy as np
import pytest

from app.ml import anomaly as A

CHANNELS = ["vibration", "temperature", "pressure", "current", "speed"]


def _healthy(n=600, seed=11):
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    return {
        "vibration": 2.1 + 0.05 * np.sin(t / 40) + rng.normal(0, 0.06, n),
        "temperature": 58 + 0.3 * np.sin(t / 55) + rng.normal(0, 0.5, n),
        "pressure": 4.2 + 0.02 * np.sin(t / 30) + rng.normal(0, 0.10, n),
        "current": 11.5 + 0.05 * np.sin(t / 50) + rng.normal(0, 0.10, n),
        "speed": 1480 + rng.normal(0, 3.0, n),
    }


def _faulted(seed=11):
    arr = _healthy(900, seed)
    # bearing wear: vibration ramps hard after sample 600
    arr["vibration"][600:] += np.linspace(0, 4.0, 300)
    return arr


def test_healthy_scores_are_not_saturated():
    arr = _healthy()
    cut = int(len(arr["vibration"]) * 0.4)
    base, forest = A.fit_baseline_and_forest({c: arr[c][:cut] for c in CHANNELS})
    scores = [A.score_window({c: arr[c][i - 11: i + 1] for c in CHANNELS}, base, forest)["score"] for i in range(cut, len(arr["vibration"]))]
    # Contract (matches the C-MAPSS operating point): healthy windows must not
    # sit at the top of the scale, and sustained health must not exceed the
    # 0.94 "critical" band. Isolated spikes are expected and are debounced by
    # the API (two consecutive windows required before an event is recorded).
    assert np.mean(scores) < 0.65, f"healthy mean too high: {np.mean(scores):.3f}"
    sustained = sum(1 for i in range(2, len(scores)) if min(scores[i - 1], scores[i]) >= 0.94)
    assert sustained <= max(2, len(scores) // 100), f"{sustained} sustained critical windows on healthy data"


def test_faulty_scores_exceed_healthy():
    h = _healthy()
    f = _faulted()
    cut = 240
    base, forest = A.fit_baseline_and_forest({c: h[c][:cut] for c in CHANNELS})
    healthy_late = [A.score_window({c: h[c][i - 11: i + 1] for c in CHANNELS}, base, forest)["score"] for i in range(len(h["vibration"]) - 100, len(h["vibration"]))]
    faulty_late = [A.score_window({c: f[c][i - 11: i + 1] for c in CHANNELS}, base, forest)["score"] for i in range(len(f["vibration"]) - 100, len(f["vibration"]))]
    assert np.mean(faulty_late) > np.mean(healthy_late) + 0.25, (
        f"expected clear separation, healthy={np.mean(healthy_late):.3f} faulty={np.mean(faulty_late):.3f}"
    )
    assert np.mean(faulty_late) > 0.85


def test_severity_thresholds_match_config():
    from app.core.config import settings

    parts = [float(x) for x in settings.anomaly_score_thresholds.split(",")]
    assert parts == [0.85, 0.90, 0.94], f"unexpected thresholds {parts}"
    assert A.DEFAULT_THRESHOLDS == (0.85, 0.90, 0.94)


def test_severity_mapping_is_monotonic():
    assert A.severity_for(0.10) == "low"
    assert A.severity_for(0.86) == "medium"
    assert A.severity_for(0.91) == "high"
    assert A.severity_for(0.95) == "critical"
    assert A.severity_for(0.90) == "medium" or A.severity_for(0.90) == "high"


def test_vectorised_path_matches_window_path():
    from ml.evaluation.anomaly_fast import vector_scores

    arr = _faulted()
    cut = 240
    base, forest = A.fit_baseline_and_forest({c: arr[c][:cut] for c in CHANNELS})
    fast = vector_scores(arr, base, forest)
    slow = np.array([A.score_window({c: arr[c][i - 11: i + 1] for c in CHANNELS}, base, forest)["score"] for i in range(12, len(arr["vibration"]))])
    n = min(len(fast), len(slow))
    assert np.max(np.abs(fast[-n:] - slow[-n:])) < 1e-3


def test_score_is_bounded():
    arr = _healthy()
    cut = 240
    base, forest = A.fit_baseline_and_forest({c: arr[c][:cut] for c in CHANNELS})
    s = A.score_window({c: arr[c][300:312] for c in CHANNELS}, base, forest)["score"]
    assert 0.0 <= s <= 1.0


def test_contributors_sorted_by_contribution():
    arr = _faulted()
    cut = 240
    base, forest = A.fit_baseline_and_forest({c: arr[c][:cut] for c in CHANNELS})
    w = {c: arr[c][890:902] for c in CHANNELS}
    r = A.score_window(w, base, forest)
    contribs = r["contributors"]
    assert len(contribs) >= 1
    vals = [abs(c["z"]) for c in contribs]
    assert vals == sorted(vals, reverse=True)
    assert contribs[0]["channel"] == "vibration", "the injected fault is on vibration"


def test_baseline_requires_enough_windows():
    """Too few baseline windows must raise a clear error, never silently fit."""
    arr = _healthy(20)
    with pytest.raises((ValueError, RuntimeError)):
        A.fit_baseline_and_forest({c: arr[c][:8] for c in CHANNELS})

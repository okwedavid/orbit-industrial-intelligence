"""Equipment health analytics — multivariate anomaly scoring.

Design (v2, after empirical calibration revealed v1 saturation):

1. Robust per-channel z-scores against a per-asset baseline (median + MAD).
2. Isolation Forest over rolling-window features (mean/std per channel).
3. **Empirical calibration**: both raw signals are converted to quantiles using
   the distribution observed ON THE BASELINE WINDOW. A value that sits inside the
   baseline's normal range maps to ~0.5; only excursions into the tail map high.
   This avoids the v1 failure where the in-sample IsolationForest offset pushed
   every window to ~1.0 (i.e. alerting on 86% of healthy windows).

The fused score is a monotone combination of the two calibrated signals.
It is an *anomaly score* (unusualness vs this machine's baseline), never a
failure probability, and never an RUL estimate.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3, "critical": 4}
ROLLING_WIDTH = 6


@dataclass
class Baseline:
    """Per-channel baseline statistics + empirical calibration reference."""

    channels: list[str]
    median: dict[str, float]
    mad: dict[str, float]
    p05: dict[str, float]
    p95: dict[str, float]
    n_samples: int
    z_reference: list[float] = field(default_factory=list)       # baseline |z|max distribution
    forest_reference: list[float] = field(default_factory=list)   # baseline forest raw distribution

    @staticmethod
    def fit(window: dict[str, np.ndarray], forest=None) -> Baseline:
        channels, med, mad, lo, hi = [], {}, {}, {}, {}
        for ch, vals in window.items():
            v = vals[~np.isnan(vals)]
            if len(v) < 8:
                continue
            channels.append(ch)
            med[ch] = float(np.median(v))
            m = float(np.median(np.abs(v - med[ch])))
            mad[ch] = float(m if m > 1e-9 else (np.std(v) * 1.4826 or 1e-9))
            lo[ch] = float(np.percentile(v, 5))
            hi[ch] = float(np.percentile(v, 95))
        b = Baseline(channels, med, mad, lo, hi, max((len(v) for v in window.values()), default=0))
        b.calibrate(window, forest)
        return b

    def calibrate(self, window: dict[str, np.ndarray], forest) -> None:
        """Store the baseline-window distributions of both raw signals."""
        n = min((len(window[c]) for c in self.channels if c in window), default=0)
        if n == 0:
            return
        zmat = np.zeros((n, len(self.channels)))
        for j, ch in enumerate(self.channels):
            vals = np.asarray(window[ch][:n], dtype=float)
            zmat[:, j] = np.abs(vals - self.median[ch]) / (1.4826 * self.mad[ch])
        self.z_reference = zmat.max(axis=1).tolist()
        if forest is not None:
            feats = rolling_features({c: np.asarray(window[c][:n], dtype=float) for c in self.channels})
            raw = -forest.score_samples(feats)
            self.forest_reference = np.asarray(raw).tolist()

    def to_dict(self) -> dict:
        return {
            "channels": self.channels, "median": self.median, "mad": self.mad,
            "p05": self.p05, "p95": self.p95, "n_samples": self.n_samples,
            "z_reference": _compress(self.z_reference), "forest_reference": _compress(self.forest_reference),
        }

    @staticmethod
    def from_dict(d: dict) -> Baseline:
        return Baseline(
            d.get("channels", []), d.get("median", {}), d.get("mad", {}), d.get("p05", {}), d.get("p95", {}),
            d.get("n_samples", 0), _expand(d.get("z_reference", [])), _expand(d.get("forest_reference", [])),
        )


def _compress(values: list[float], max_points: int = 400) -> list[float]:
    if len(values) <= max_points:
        return [float(v) for v in values]
    idx = np.linspace(0, len(values) - 1, max_points).astype(int)
    return [float(values[i]) for i in idx]


def _expand(values: list[float]) -> list[float]:
    return [float(v) for v in values]


def robust_z(value: float, ch: str, b: Baseline) -> float:
    mad = b.mad.get(ch) or 1e-9
    return abs(value - b.median.get(ch, value)) / (1.4826 * mad)


def rolling_features(window: dict[str, np.ndarray], width: int = ROLLING_WIDTH) -> np.ndarray:
    """Rolling mean and std per channel for every timestep. Shape (n, 2*channels)."""
    n = min((len(v) for v in window.values()), default=0)
    if n == 0:
        return np.empty((0, 0))
    cols = []
    for _ch, v in window.items():
        s = np.asarray(v[-n:], dtype=float)
        pad = np.r_[np.full(width - 1, s[0]), s]
        mean = np.convolve(pad, np.ones(width) / width, mode="valid")
        sq = np.r_[np.full(width - 1, s[0] ** 2), s**2]
        var = np.convolve(sq, np.ones(width) / width, mode="valid") - mean**2
        cols += [mean, np.sqrt(np.clip(var, 0, None))]
    return np.column_stack(cols)


def _rolling_features(window: dict[str, np.ndarray], channels: list[str], width: int = ROLLING_WIDTH) -> np.ndarray:
    """Channel-ordered rolling features (used by the scorer)."""
    return rolling_features({c: window[c] for c in channels if c in window}, width)


def _percentile_rank(value: float, reference: list[float]) -> float:
    if not reference:
        return 0.0
    arr = np.asarray(reference, dtype=float)
    return float((arr <= value).mean())


MIN_BASELINE_SAMPLES = 24
DEFAULT_THRESHOLDS: tuple[float, float, float] = (0.85, 0.90, 0.94)


def severity_for(score: float, thresholds: tuple[float, float, float] = DEFAULT_THRESHOLDS) -> str:
    """Map a fused anomaly score to an ORBIT severity band.

    Bands (shipped defaults): <0.85 low · 0.85–0.90 medium · 0.90–0.94 high ·
    >=0.94 critical. A score is *not* a probability of failure — see model card.
    """
    t_low, t_med, t_high = thresholds
    if score >= t_high:
        return "critical"
    if score >= t_med:
        return "high"
    if score >= t_low:
        return "medium"
    return "low"


def score_window(
    window: dict[str, np.ndarray],
    baseline: Baseline,
    forest=None,
    user_thresholds: tuple[float, float, float] = DEFAULT_THRESHOLDS,
) -> dict:
    """Score the most recent point of a telemetry window.

    Returns an anomaly score in [0,1] where ~0.5 = typical for this machine's
    baseline and >0.9 = deep excursion into the baseline tail.
    """
    channels = [c for c in baseline.channels if c in window and len(window[c])]
    if not channels:
        return {"score": 0.0, "severity": "low", "contributors": [], "quality": "insufficient_data"}

    zs = {ch: robust_z(float(window[ch][-1]), ch, baseline) for ch in channels}
    z_max = max(zs.values())
    z_component = _percentile_rank(z_max, baseline.z_reference)

    forest_component = 0.0
    if forest is not None and baseline.forest_reference:
        feats = _rolling_features(window, channels)
        if feats.shape[0]:
            raw = float(-forest.score_samples(feats[-1:])[0])
            forest_component = _percentile_rank(raw, baseline.forest_reference)

    score = 0.6 * forest_component + 0.4 * z_component if forest is not None and baseline.forest_reference else z_component
    score = float(np.clip(score, 0, 1))
    severity = severity_for(score, user_thresholds)

    contributors = sorted(
        (
            {
                "channel": ch,
                "value": round(float(window[ch][-1]), 4),
                "expected_median": round(baseline.median.get(ch, float("nan")), 4),
                "expected_p05": round(baseline.p05.get(ch, float("nan")), 4),
                "expected_p95": round(baseline.p95.get(ch, float("nan")), 4),
                "z": round(float(z), 3),
            }
            for ch, z in zs.items()
        ),
        key=lambda c: c["z"],
        reverse=True,
    )[:3]

    missing = [c for c in baseline.channels if c not in window or not len(window[c])]
    quality = "good" if not missing else ("partial" if len(missing) < len(baseline.channels) else "missing")
    observed = float(window[contributors[0]["channel"]][-1]) if contributors else None
    lead = contributors[0]["channel"] if contributors else None
    return {
        "score": round(score, 4),
        "severity": severity,
        "contributors": contributors,
        "quality": quality,
        "observed": round(observed, 4) if observed is not None else None,
        "observed_channel": lead,
        "expected_range": [
            round(baseline.p05.get(lead, float("nan")), 4) if lead else None,
            round(baseline.p95.get(lead, float("nan")), 4) if lead else None,
        ],
    }


def fit_forest(window: dict[str, np.ndarray], baseline_channels: list[str]):
    """IsolationForest fitted on rolling features of the baseline window."""
    from sklearn.ensemble import IsolationForest

    feats = _rolling_features(window, baseline_channels)
    if feats.shape[0] < 40:
        return None
    forest = IsolationForest(n_estimators=200, max_samples=min(256, feats.shape[0]), contamination="auto", random_state=42)
    forest.fit(feats)
    return forest


def fit_baseline_and_forest(
    window: dict[str, np.ndarray], min_samples: int = MIN_BASELINE_SAMPLES
) -> tuple[Baseline, object]:
    """Canonical fit order used by training, evaluation and serving.

    Fit the IsolationForest on the baseline window FIRST, then build the
    calibrated Baseline (which needs the forest to record its reference
    distribution). Keeping one entry point prevents fit-order drift.
    """
    channels = list(window.keys())
    n = min(len(v) for v in window.values()) if window else 0
    if n < min_samples:
        raise ValueError(
            f"Baseline needs at least {min_samples} samples per channel "
            f"(received {n}); anomalies cannot be scored against an under-sized baseline."
        )
    forest = fit_forest(window, channels)
    baseline = Baseline.fit(window, forest)
    return baseline, forest

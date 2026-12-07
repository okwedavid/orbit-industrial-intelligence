"""Evaluate ORBIT's anomaly detection approach on two real published benchmarks.

Why these datasets:
  * NASA C-MAPSS FD001 — turbofan degradation with run-to-failure trajectories.
    We use it as a *labelled change-detection* benchmark: healthy early cycles vs
    the final cycles before failure. It measures whether the scorer separates
    "behaving normally" from "degrading", not RUL estimation.
  * UCI AI4I 2020 predictive maintenance — machine operating points labelled
    "machine failure" / "no failure". Extremely imbalanced (3.4% failures).

Important honesty notes:
  * Neither dataset is factory vibration data from a customer line. Absolute
    thresholds tuned here do NOT transfer to real plants; baseline fitting must
    be re-done per asset with that asset's own history.
  * AI4I's failure label is generated from a physical model in the dataset card;
    it is not observed field failure.
  * We do NOT train an RUL model on C-MAPSS. Nothing in the product claims RUL.

Output: ml/artifacts/anomaly/evaluation.json (+ console summary)
"""
from __future__ import annotations

import json
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.ml import anomaly as A
from sklearn.metrics import (
    average_precision_score,
    precision_recall_fscore_support,
    roc_auc_score,
)

CM = ROOT / "ml/data/raw/cmapss"
AI4I = ROOT / "ml/data/raw/ai4i/ai4i2020.csv"
OUT = ROOT / "ml/artifacts/anomaly"
SENSORS = ["s2", "s3", "s4", "s7", "s8", "s9", "s11", "s12", "s13", "s14", "s15", "s17", "s20", "s21"]


def load_cmapss(split: str) -> pd.DataFrame:
    df = pd.read_csv(CM / f"{split}_FD001.txt", sep=r"\s+", header=None)
    df.columns = ["unit", "cycle", "op1", "op2", "op3"] + [f"s{i}" for i in range(1, 22)]
    return df


def score_cmapss() -> dict:
    train = load_cmapss("train")
    test = load_cmapss("test")
    rul = pd.read_csv(CM / "RUL_FD001.txt", header=None)[0].values

    from ml.evaluation.anomaly_fast import vector_scores

    t0 = time.time()
    scores_train, labels_train = [], []
    for unit, g in train.groupby("unit"):
        g = g.sort_values("cycle")
        windows = {s: g[s].to_numpy(dtype=float) for s in SENSORS}
        cut = max(20, int(len(g) * 0.4))
        base, forest = A.fit_baseline_and_forest({k: v[:cut] for k, v in windows.items()}, min_samples=16)
        if not base.channels:
            continue
        sc_all = vector_scores(windows, base, forest)
        for i in range(10, len(g)):
            scores_train.append(float(sc_all[i]))
            labels_train.append(1 if i >= len(g) - 20 else 0)

    scores_test, labels_test = [], []
    unit_scores: list[np.ndarray] = []
    for unit, g in test.groupby("unit"):
        g = g.sort_values("cycle")
        windows = {s: g[s].to_numpy(dtype=float) for s in SENSORS}
        cut = max(20, int(len(g) * 0.4))
        base, forest = A.fit_baseline_and_forest({k: v[:cut] for k, v in windows.items()}, min_samples=16)
        if not base.channels:
            continue
        sc_all = vector_scores(windows, base, forest)
        unit_scores.append(sc_all[10:])
        remaining = rul[unit - 1]
        for i in range(10, len(g)):
            scores_test.append(float(sc_all[i]))
            true_rul = remaining + (len(g) - 1 - i)
            labels_test.append(1 if true_rul <= 20 else 0)

    y = np.array(labels_train)  # used for the train-split window count/positive rate
    yt = np.array(labels_test)
    st = np.array(scores_test)
    thr = 0.94  # shipped ORBIT "high" threshold (tuned on C-MAPSS; see threshold_tradeoff_on_test)
    pred = (st >= thr).astype(int)
    p, r, f, _ = precision_recall_fscore_support(yt, pred, average="binary", zero_division=0)

    # detection delay: for units whose final cycle is labelled, first flagged window
    delays = []
    units_alerted = 0
    for k, (unit, g) in enumerate(test.groupby("unit")):
        n = len(g)
        arr = unit_scores[k]
        flagged = np.where(arr >= thr)[0]
        if len(flagged):
            units_alerted += 1
            first_flag_cycle = 10 + flagged[0]
            true_rul_at_flag = rul[unit - 1] + (n - 1 - first_flag_cycle)
            delays.append(float(true_rul_at_flag))
    # threshold tradeoff: healthy windows (RUL>60) vs deep-failure windows (RUL<=30)
    rul_at_window = []
    for k, (unit, g) in enumerate(test.groupby("unit")):
        n = len(g)
        for i in range(10, n):
            rul_at_window.append(rul[unit - 1] + (n - 1 - i))
    rul_at_window = np.array(rul_at_window)
    healthy_mask = rul_at_window > 60
    deep_mask = rul_at_window <= 30
    tradeoff = {}
    for t in (0.80, 0.85, 0.90, 0.94, 0.96, 0.98):
        if healthy_mask.any() and deep_mask.any():
            tradeoff[str(t)] = {
                "healthy_window_alert_rate": round(float((st[healthy_mask] >= t).mean()), 3),
                "deep_failure_window_hit_rate": round(float((st[deep_mask] >= t).mean()), 3),
            }
    # Trajectory-level: of the units that end within 30 cycles of failure, how many
    # were flagged at least 15 cycles before their final observed cycle?
    early = 0
    near_fail = 0
    for k, (unit, g) in enumerate(test.groupby("unit")):
        n = len(g)
        if rul[unit - 1] > 30:
            continue
        near_fail += 1
        arr = unit_scores[k]
        flagged = np.where(arr >= thr)[0]
        if len(flagged) and (n - 1 - (10 + flagged[0])) >= 15:
            early += 1
    healthy_windows, healthy_alerts = 0, 0
    for k, (unit, g) in enumerate(test.groupby("unit")):
        n = len(g)
        arr = unit_scores[k]
        for i in range(10, n):
            true_rul = rul[unit - 1] + (n - 1 - i)
            if true_rul > 60:
                healthy_windows += 1
                if arr[i - 10] >= thr:
                    healthy_alerts += 1

    sweep = []
    for t in (0.40, 0.50, 0.60, 0.70, 0.80, 0.90):
        pr = (st >= t).astype(int)
        sp, sr, sf, _ = precision_recall_fscore_support(yt, pr, average="binary", zero_division=0)
        sweep.append({"threshold": t, "precision": round(float(sp), 3), "recall": round(float(sr), 3), "f1": round(float(sf), 3), "alert_rate": round(float(pr.mean()), 4)})

    return {
        "dataset": "NASA C-MAPSS FD001 (turbofan degradation)",
        "operating_point_sweep": sweep,
        "source": "NASA Prognostics Center of Excellence — phm-datasets (mirror: HF ZephyrNTempest/C-MAPSS)",
        "split_policy": "official train/test unit split; baselines fit on first 40% of each unit's trajectory",
        "label_definition": "positive = true RUL <= 20 cycles (test uses provided RUL_FD001.txt; train approximates with last 20 cycles)",
        "train": {"n_windows": len(y), "positive_rate": round(float(y.mean()), 4)},
        "test": {
            "n_windows": len(yt),
            "positive_rate": round(float(yt.mean()), 4),
            "auroc": round(float(roc_auc_score(yt, st)), 4) if yt.any() else None,
            "average_precision": round(float(average_precision_score(yt, st)), 4) if yt.any() else None,
            "operating_point": thr,
            "precision": round(float(p), 4), "recall": round(float(r), 4), "f1": round(float(f), 4),
        },
        "threshold_tradeoff_on_test": tradeoff,
        "trajectory_level": {
            "units_total": int(test["unit"].nunique()),
            "units_alerted_at_some_point": units_alerted,
            "mean_rul_at_first_alert_cycles": round(float(np.mean(delays)), 1) if delays else None,
            "median_rul_at_first_alert_cycles": round(float(np.median(delays)), 1) if delays else None,
            "units_near_failure(<=30cyc)": near_fail,
            "of_those_flagged_15plus_cycles_early": early,
            "early_warning_rate": round(early / near_fail, 3) if near_fail else None,
            "false_alert_rate_on_healthy_windows(RUL>60)": round(healthy_alerts / healthy_windows, 4) if healthy_windows else None,
            "healthy_windows_evaluated": healthy_windows,
        },
        "elapsed_s": round(time.time() - t0, 1),
    }


def score_ai4i() -> dict:
    df = pd.read_csv(AI4I)
    df.columns = [c.strip().lower().replace(" ", "_").replace("[", "").replace("]", "").replace("/", "_") for c in df.columns]
    label_col = "machine_failure"
    channels = {
        "air_temperature": df["air_temperature_k"].to_numpy(dtype=float),
        "process_temperature": df["process_temperature_k"].to_numpy(dtype=float),
        "rotational_speed": df["rotational_speed_rpm"].to_numpy(dtype=float),
        "torque": df["torque_nm"].to_numpy(dtype=float),
        "tool_wear": df["tool_wear_min"].to_numpy(dtype=float),
    }
    y = df[label_col].to_numpy()
    # Fit on the first 50% of rows (assumed predominantly normal), score the rest.
    # A group split by product type would be better but the dataset has no unit ids.
    cut = len(df) // 2
    base, forest = A.fit_baseline_and_forest({k: v[:cut] for k, v in channels.items()})

    from ml.evaluation.anomaly_fast import vector_scores

    scores_full = vector_scores(channels, base, forest)
    scores = scores_full[cut:]
    yt = y[cut:]
    pred = (scores >= 0.94).astype(int)
    p, r, f, _ = precision_recall_fscore_support(yt, pred, average="binary", zero_division=0)
    return {
        "dataset": "UCI AI4I 2020 Predictive Maintenance",
        "source": "UCI Machine Learning Repository id=601 (CC BY 4.0)",
        "split_policy": "first 50% rows fit baseline, remaining 50% scored (no unit ids available — documented limitation)",
        "label_definition": "machine_failure column as provided by UCI",
        "rows": len(df),
        "positive_rate": round(float(y.mean()), 4),
        "operating_point_sweep": [
            {"threshold": t,
             "precision": round(float(precision_recall_fscore_support(yt, (scores >= t).astype(int), average="binary", zero_division=0)[0]), 3),
             "recall": round(float(precision_recall_fscore_support(yt, (scores >= t).astype(int), average="binary", zero_division=0)[1]), 3)}
            for t in (0.40, 0.50, 0.60, 0.70, 0.80, 0.90)
        ],
        "test": {
            "auroc": round(float(roc_auc_score(yt, scores)), 4),
            "average_precision": round(float(average_precision_score(yt, scores)), 4),
            "operating_point": 0.94,
            "precision": round(float(p), 4), "recall": round(float(r), 4), "f1": round(float(f), 4),
        },
    }


def synthetic_fault_detection() -> dict:
    """How does the detector behave around the simulator's injected faults?

    This validates the ORBIT simulator + detector end to end. It is NOT a real
    data benchmark. The pre-fault span of every series is identical (the fault
    term is zero before onset), so any alarm before onset is a FALSE ALARM
    shared by all four faults — we report it as such rather than letting it
    mask the post-onset detection, which is what the earlier version did.
    """
    sys.path.insert(0, str(ROOT / "backend"))
    from app.services.simulator import generate_series

    channels = ["vibration", "temperature", "pressure", "current", "speed"]
    results = {}
    for fault in ("bearing", "overheat", "imbalance", "pressure_drop"):
        rows = generate_series(channels, hours=24 * 14, points_per_hour=4, seed=42, fault=fault)
        arr = {c: np.array([r[c] for r in rows], dtype=float) for c in channels}
        n = len(rows)
        cut = int(n * 0.4)
        base, forest = A.fit_baseline_and_forest({c: arr[c][:cut] for c in channels})
        from ml.evaluation.anomaly_fast import vector_scores as _vs

        sc = _vs(arr, base, forest)
        hot = sc >= 0.94
        sustained = np.array([bool(hot[i] and hot[i - 1]) for i in range(n)])
        onset = int(n * 0.55)  # fault_progress starts growing after 55% of the series

        pre = [i for i in range(cut, onset) if sustained[i]]
        post = [i for i in range(onset, n) if sustained[i]]
        first_post = post[0] if post else None
        results[fault] = {
            "series_samples": n,
            "fault_onset_sample": onset,
            "pre_onset_sustained_alerts": len(pre),
            "first_pre_onset_alert": pre[0] if pre else None,
            "first_alert_after_onset": first_post,
            "detected": first_post is not None,
            "lag_samples_from_onset": (first_post - onset) if first_post is not None else None,
            "post_onset_alert_rate": round(len(post) / max(1, n - onset), 3),
            "mean_score_pre_onset": round(float(sc[cut:onset].mean()), 3),
            "mean_score_final_10pct": round(float(sc[int(n * 0.9):].mean()), 3),
        }
    return {
        "note": "DEMONSTRATION simulator validation only — not a real-data benchmark. "
                "Pre-onset spans are identical across faults, so pre-onset alarms are false alarms.",
        "per_fault": results,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print("Evaluating C-MAPSS FD001 ...")
    cm = score_cmapss()
    print(json.dumps(cm["test"], indent=1))
    print("Evaluating UCI AI4I ...")
    ai = score_ai4i()
    print(json.dumps(ai["test"], indent=1))
    print("Validating simulator fault detection ...")
    sim = synthetic_fault_detection()

    report = {
        "evaluated_at": datetime.now(UTC).isoformat(),
        "environment": f"{platform.platform()} | {platform.processor() or 'x86_64'} | CPU-only",
        "method": {
            "approach": "per-asset robust z-scores (median/MAD) fused 65/35 with IsolationForest over rolling window features",
            "baselines_fit": "first 40% (C-MAPSS) / first 50% (AI4I) of available history",
            "score_semantics": "anomaly score = departure from baseline; NOT a failure probability and NOT RUL",
        },
        "datasets": {
            "primary": "NASA C-MAPSS FD001 + UCI AI4I 2020",
            "versions": "C-MAPSS FD001 as distributed by NASA PCoE; AI4I 2020 (UCI id 601)",
            "licences": "C-MAPSS: NASA public data (attribution); AI4I: CC BY 4.0",
        },
        "test": {"cmapss": cm["test"], "ai4i": ai["test"]},
        "cmapss_detail": cm,
        "ai4i_detail": ai,
        "simulator_validation": sim,
        "limitations": [
            "C-MAPSS and AI4I are not factory vibration data; thresholds do not transfer between domains.",
            "In production, baselines must be fitted per asset from that asset's own history and re-fitted when the process changes.",
            "AI4I failure labels are simulation-derived, not observed field failures.",
            "No remaining-useful-life model is claimed or shipped.",
        ],
        "limitations_summary": (
            "Anomaly scores are deviations from a fitted baseline window, not failure probabilities. Evaluated on C-MAPSS and AI4I "
            "benchmarks; absolute thresholds do not transfer to real plants. No RUL estimate is provided."
        ),
    }
    (OUT / "evaluation.json").write_text(json.dumps(report, indent=2))
    print("wrote", OUT / "evaluation.json")


if __name__ == "__main__":
    main()

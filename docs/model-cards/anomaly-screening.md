# Model card — `orbit-anomaly-v1`

**Task.** Flag windows of multivariate sensor telemetry that depart from a machine's own established behaviour, with a severity band and the signals responsible.

| | |
|---|---|
| Model key | `orbit-anomaly-v1` |
| Version | 1.0 |
| Task type | Unsupervised anomaly screening (no failure labels required at fit time) |
| Framework | Robust z-scores (median/MAD) + scikit-learn IsolationForest, percentile-calibrated |
| Artifact | `ml/artifacts/anomaly/evaluation.json` (evaluation); the scorer itself is code in `backend/app/ml/anomaly.py` |
| Evaluated | 2026-12-06, CPU only |
| Status | Active in the demonstration deployment |

## What this model is

A **departure detector**, not a failure predictor.

It learns what "normal" looks like for one machine from a baseline window of that machine's own history, then scores subsequent windows by how far they sit from that learned distribution. The output answers *"is this behaving unlike itself, how strongly, and in which channel?"* — nothing more.

## What this model is explicitly not

- **Not a failure probability.** The score is a calibrated rank against the baseline distribution. A score of 0.97 does not mean a 97% chance of failure; it means this window sits above 97% of baseline windows. The interface states this next to the number.
- **Not a remaining-useful-life model.** No RUL is estimated, displayed or claimed. See the README §24.
- **Not a diagnosis.** Knowing that vibration leads does not establish a bearing fault; a human investigates.
- **Not a control system.** ORBIT is advisory and never actuates.

## Method

For each machine, over a rolling window (12 samples, width 6 features per channel):

```
per channel:
    z_ch      = (median(window) − median(baseline)) / (1.4826 · MAD(baseline))
    rolling features (mean, std, slope, range, last, level-shift) → IsolationForest

fused score = 0.6 · percentileRank(forest_score | baseline forest scores)
            + 0.4 · percentileRank(max_ch |z_ch| | baseline z values)
```

Both percentile references are computed **from the baseline window itself** at fit time, so the score is on a comparable 0–1 scale across machines and re-fits.

### Why percentile calibration (a real bug, recorded)

The first implementation normalised the IsolationForest output against a fixed offset. In-sample, every baseline window scored ≈1.0, so a healthy machine looked maximally anomalous. Every downstream metric was meaningless. The fix — ranking against the baseline distribution — is guarded by `test_healthy_scores_are_not_saturated`, which fails if healthy windows saturate again.

### Debouncing

An anomaly **event** is recorded only after two consecutive alerting windows. Isolated single-sample excursions are common in real telemetry (a sensor blip, a load transient); they remain visible in the series but do not create an incident requiring a human. This is enforced in `services/telemetry.py`.

## Evaluation

Source of truth: `ml/artifacts/anomaly/evaluation.json`. Positive label for C-MAPSS is **true RUL ≤ 20 cycles**.

### NASA C-MAPSS FD001 — window level

| Metric | Value |
|---|---|
| Windows | 12,096 |
| Positive rate | 1.02% |
| AUROC | **0.9421** |
| Average precision | 0.0808 |
| Precision / Recall @ 0.94 | 0.037 / 1.000 |

Window-level precision is low because the test trajectories are late-life dominated — most windows are a healthy machine that happens to be in the test file. **This is why the operational view is trajectory-level, below.** Reporting only the window-level precision would be technically true and practically misleading.

### NASA C-MAPSS FD001 — trajectory level (the operationally meaningful view)

| Metric | Value |
|---|---|
| Units that alerted at some point | 100 / 100 |
| Units ending ≤ 30 cycles from failure | 25 |
| Of those, flagged ≥ 15 cycles early | **25 / 25** |
| Median cycles of lead before trajectory end | **186** |
| Healthy-window false-alert rate (RUL > 60) @ 0.94 | **19.4%** |
| Deep-failure window hit rate @ 0.94 | **100%** |
| Healthy windows evaluated | 10,856 |

### Operating-point trade-off (shipped defaults in bold)

| Threshold | Healthy FP (RUL>60) | Deep-failure hit (RUL≤30) |
|---|---|---|
| 0.90 | 27.1% | 100% |
| **0.94** | **19.4%** | **100%** |
| 0.98 | 7.8% | 98.8% |

0.94 was chosen as the shipped default: it retains every deep-failure window while cutting healthy false alerts relative to 0.90. **19.4% is high.** It is acceptable for advisory screening with human review; it would not be acceptable for automated action. A production deployment must re-tune this against the plant's own tolerance.

### UCI AI4I 2020

| Metric | Value |
|---|---|
| AUROC | 0.7343 |
| Average precision | 0.0788 |
| Precision / Recall @ 0.94 | 0.072 / 0.077 |

A harder dataset with **simulation-derived** failure labels. Reported as-is; it is the honest lower bound of the two.

### Demonstrator validation (not a benchmark)

The ORBIT simulator injects four fault modes. All four were detected after onset:

| Fault | First alert after onset | Lag (samples) | Score: pre-onset → final 10% |
|---|---|---|---|
| bearing | sample 811 (onset 739) | 72 | 0.557 → 0.986 |
| imbalance | 801 | 62 | 0.557 → 0.984 |
| pressure_drop | 849 | 110 | 0.557 → 0.911 |
| overheat | 918 | 179 | 0.557 → 0.957 |

At the 15-minute cadence this is a detection lag of roughly 15–45 hours after the fault starts developing. The pre-onset span is **identical** across the four series (the fault term is zero before onset), so the single pre-onset false alarm at sample 626 appears in all four and is reported as one shared false alarm across ~880 healthy samples per series.

## Limitations

1. **Thresholds were calibrated on research datasets and the demo plant, not on the customer's assets.** A real deployment must re-fit per asset and re-tune the trade-off.
2. Baseline windows must represent healthy operation. If a baseline is fitted while a fault is already developing, the model learns the fault as normal.
3. Process changes (new product, new setpoint, seasonal load) invalidate old baselines; re-fitting is an operational requirement, not an optional one.
4. The score depends on all channels supplied; a missing channel degrades the result and the data-quality report should gate interpretation.
5. Not validated on real factory vibration data in this build.
6. No uncertainty interval on the score itself.

## Operational guidance

- Treat `critical` as *investigate now*, not *shut down*.
- Use the contributing signals to route the investigation.
- Record the outcome (confirmed / false alarm) so thresholds can be tuned with real feedback — this is the fastest route to lower false-alert rates.

## Reproducibility

```bash
python -m ml.evaluation.evaluate_anomaly     # regenerates ml/artifacts/anomaly/evaluation.json
```

## Data attribution

- NASA C-MAPSS turbofan degradation dataset, NASA Prognostics Center of Excellence (mirror: HF `ZephyrNTempest/C-MAPSS`).
- AI4I 2020 Predictive Maintenance Dataset, UCI ML Repository, id 601, **CC BY 4.0**.

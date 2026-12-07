# Evaluation

Every number in this project comes from a script that can be re-run. The JSON artifacts are the source of truth; this page explains how to reproduce and how to read them.

## Running everything

```bash
make eval
# or individually:
python -m ml.evaluation.evaluate_anomaly
python -m ml.evaluation.evaluate_retrieval
python -m ml.evaluation.tune_vision_threshold
```

| Artifact | Produced by |
|---|---|
| `ml/artifacts/vision/msdd-cls-v1.metrics.json` | `ml/training/train_vision.py` + `tune_vision_threshold.py` |
| `ml/artifacts/anomaly/evaluation.json` | `ml/evaluation/evaluate_anomaly.py` |
| `ml/artifacts/rag/retrieval_evaluation.json` | `ml/evaluation/evaluate_retrieval.py` |

## Vision

Held-out test split, threshold tuned on validation only.

| Metric | Test |
|---|---|
| Image AUROC | 0.9008 |
| Average precision | 0.98 |
| Decision P / R / F1 | 0.905 / 0.912 / 0.908 |
| Tile AUROC | 0.9545 |
| Tile recall @0.4 / image hit / IoU | 0.745 / 0.816 / 0.491 |
| Defect-type accuracy (given detected) | 0.605 |

**Read with care:** the decision head is credible; the type head is not. Porosity carries the type head (F1 0.864, n=46); Fold (0.222, n=5) and Oxidation (0.200, n=12) are effectively unlearned at this data size. Report type only as a hint for the inspector.

## Anomaly screening

### Why two views

Window-level precision on C-MAPSS looks terrible (0.037) and window-level recall looks perfect (1.0) at 0.94. Both are true and both are misleading, because the test trajectories are late-life dominated: a positive window is rare, and a machine near failure almost always looks anomalous. The **trajectory-level** view answers the operational question — *of the machines that actually reached failure, how many did we flag, and how early?*

### Trajectory results

| Metric | Value |
|---|---|
| Units flagged at some point | 100/100 |
| Near-failure units (ending ≤30 cycles) | 25 |
| …flagged ≥15 cycles early | 25/25 |
| Median lead before trajectory end | 186 cycles |
| Healthy-window false alerts (RUL>60), @0.94 | 19.4% |
| Deep-failure windows hit, @0.94 | 100% |

### Threshold trade-off

| Threshold | Healthy FP | Deep-failure hit |
|---|---|---|
| 0.90 | 27.1% | 100% |
| 0.94 | 19.4% | 100% |
| 0.98 | 7.8% | 98.8% |

Shipped default is 0.94. **A real plant should re-tune this.** The script emits the full sweep so the trade-off can be reasoned about with the plant's own data.

### AI4I

AUROC 0.7343, AP 0.0788. Simulation-derived labels, harder distribution, reported without dressing.

### Simulator validation

Not a benchmark. It validates that the simulator and the detector interoperate: all four injected fault modes are detected after onset with a lag of 15–45 h at the 15-minute cadence, and there is exactly one shared pre-onset false alarm (the pre-onset spans are byte-identical across faults by construction). An earlier version of this check reported `detected: false` because it looked at the *first* alert — which was that shared pre-onset false alarm. The rewrite reports both events honestly instead of letting the earlier one mask the later.

## Retrieval

n=12 labelled questions, 4-document demo corpus, 12 chunks.

| Embedder | hit@1 | MRR@5 | nDCG@5 |
|---|---|---|---|
| hashing (no IDF) | 0.92 | 0.944 | 0.716 |
| **hashing + IDF (shipped)** | **0.92** | **0.958** | **0.792** |

This is a small set on a fictional corpus. It shows IDF weighting improves ranking and is not evidence of general RAG quality. The artifact carries that caveat in a field, not just in this document.

## What was NOT evaluated

- Real factory telemetry (none was available or permitted).
- Real customer defect images.
- RUL accuracy (no RUL model exists).
- Adversarial or distribution-shift robustness.
- Cost per inference at scale.
- Multi-tenant performance isolation.

## Reproducibility notes

- All runs are CPU-only and deterministic given the same data and seeds.
- The vision trainer caches extracted tile features (`npz`) so re-runs are cheap and comparable.
- The fast vectorised scorer used by evaluation is proven equal to the serving scorer (`test_vectorised_path_matches_window_path`, max deviation 3e-5).
- Environment and platform strings are recorded in `anomaly/evaluation.json`.

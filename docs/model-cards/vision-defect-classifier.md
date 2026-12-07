# Model card — `msdd-cls-v1`

**Task.** Surface-defect inspection for machined metal parts: pass / review / fail, plus a defect-type label and a localisation heatmap.

| | |
|---|---|
| Model key | `msdd-cls-v1` |
| Version | 1.0 |
| Task type | Image classification (defect present) + tile-level detection |
| Framework | scikit-learn (HistGradientBoosting) + logistic regression, joblib |
| Artifact | `ml/artifacts/vision/msdd-cls-v1.joblib` (≈0.5 MB) |
| SHA-256 | recorded in `ml/artifacts/vision/msdd-cls-v1.metrics.json` → `performance.artifact_sha256` |
| Trained | 2026-12-06, CPU-only, 226 s |
| Owner | ORBIT platform team |
| Status | Active in the demonstration deployment |

## Intended use

ORBIT uses this model to give a quality inspector a **first-pass, human-reviewable** signal on machined metal surfaces: which images contain a defect, roughly where, and which defect type the model believes it is. It is advisory. A human confirms, rejects, or sends for rework through the inspection review workflow.

## Out-of-scope use

- **Not** a general-purpose defect detector. It was trained on six defect classes of circular machined metal surfaces. Textiles, glass, PCB, food, weld seams and castings are out of scope; accuracy there is unknown and must not be inferred from these metrics.
- **Not** suitable for automated accept/reject on a production line without a qualified inspector and a site-specific validation study.
- **Not** a safety or compliance instrument.
- **Not** a severity or root-cause estimator. It says *what* and *roughly where*, not *why* or *how bad*.

## Training data

| | |
|---|---|
| Dataset | MSDD metal-surface defect — `rltjr/metal-surface-defect-v1` |
| Licence | **CC BY 4.0** |
| Size | 1,495 images, 512×512 |
| Classes | Dark Spot, Fold, Oxidation, Porosity, Scratch, Stain (+ normal) |
| Splits | Part-level 1195 / 150 / 150 — **no image leakage between splits** |
| Provenance | Cleaned re-split of MSDD-Prompt-Learning; 244 empty-label normal images removed and a Normal polygon class removed |
| Audit | `python ml/training/vision_dataset.py ml/data/raw/msdd` (part-level split verification) |

The split is by **part**, not by image: multiple views of the same physical part stay in one split. This matters — image-level splits leak and inflate accuracy.

## Method

1. Images are decoded, validated (magic bytes, dimensions) and downscaled as needed.
2. **Image-level features**: colour and texture summaries over the whole part.
3. **Tile-level features**: 64×64 tiles sharing the *same* feature extractor as inference (`app/ml/vision_features.py`), so training and serving cannot drift.
4. Image classifier (HistGradientBoosting) → defect probability.
5. Tile detector (logistic regression) → per-tile defect probability → heatmap.
6. Decision threshold is **tuned on validation only** (0.61), never on test.

## Evaluation

Held-out **test split** (150 images), CPU only. Source of truth: `ml/artifacts/vision/msdd-cls-v1.metrics.json`.

### Decision quality

| Metric | Value |
|---|---|
| Image AUROC | **0.9008** |
| Average precision | 0.98 |
| Precision / Recall / F1 (defect vs normal) | 0.905 / 0.912 / **0.908** |

### Localisation

| Metric (@ tile threshold 0.4) | Value |
|---|---|
| Tile recall | 0.745 |
| Image hit rate | 0.816 |
| Mean IoU | 0.491 |
| Tile AUROC | 0.9545 |

Threshold selection (recorded verbatim in the artifact): the sweep maximised tile recall subject to an image hit rate ≥ 0.90 on validation, then froze the choice before touching test. On validation, 0.3–0.35 gave the best hit rate (0.886) — the ≥0.90 constraint was therefore **not** met by any candidate threshold, and 0.4 was retained. This is documented as an unmet target, not a met one.

### Defect-type head — weak, and said so

Accuracy when both ground truth and prediction are defective: **0.605**.

| Class | Precision | Recall | F1 | Test support |
|---|---|---|---|---|
| Porosity | 0.905 | 0.826 | **0.864** | 46 |
| Stain | 0.600 | 0.818 | 0.692 | 11 |
| Dark Spot | 0.333 | 0.500 | 0.400 | 18 |
| Scratch | 0.643 | 0.273 | 0.383 | 33 |
| Fold | 0.250 | 0.200 | 0.222 | 5 |
| Oxidation | 0.167 | 0.250 | 0.200 | 12 |

**Interpretation.** The binary decision is production-credible; the type head is not. ORBIT surfaces `type_confidence` next to the label and the review workflow exists precisely because the type may be wrong. Do not report a defect type as fact.

### Performance

| | |
|---|---|
| Inference | CPU, single image, tens of milliseconds (see `inference_ms` per inspection) |
| Memory | model artifact ≈0.5 MB |
| Hardware | no GPU; runs on the 2 vCPU development machine |

## Limitations

1. Machined metal surfaces only.
2. Type classification weak on Fold and Oxidation.
3. Localisation is coarse (IoU ≈0.49) — it points at a region, it does not trace a boundary.
4. Trained on a research corpus; lighting, camera and part geometry in a real cell will differ. **A site-specific validation set is required before any customer relies on it.**
5. No calibrated uncertainty beyond the confidence score; confidence is not probability of correctness.
6. No coverage for defect severities or dimensional measurement.

## Ethical and operational considerations

- Human-in-the-loop by construction: the review workflow records a human verdict for every inspection when used as intended.
- The model's output is framed as a *finding*, never as an automated disposition.
- Demo data is separated from customer data by the `is_demo` flag so no one mistakes seeded results for their own production quality.

## Reproducibility

```bash
python ml/training/vision_dataset.py ml/data/raw/msdd   # audit layout and splits
python -m ml.training.train_vision                      # train (cached tile features)
python -m ml.evaluation.tune_vision_threshold           # validation-only sweep
```

Artifacts are deterministic given the cached feature set; the metrics JSON records the environment and checksums.

## Attribution

Dataset: MSDD metal-surface defect, CC BY 4.0, via Hugging Face `rltjr/metal-surface-defect-v1`; upstream MSDD-Prompt-Learning. Attribution is preserved here and in the repository README per the licence terms.

# Documentation index

| Document | What it answers |
|---|---|
| [Architecture](architecture.md) | How the pieces fit, why a monolith, the seams that allow growth |
| [API reference](api.md) | Every endpoint, request/response shapes, capabilities — verified against the live OpenAPI spec |
| [Security](security.md) | Threat model, auth, RBAC, org isolation, and **what is not covered** |
| [Deployment](deployment.md) | Native (verified), Compose (authored), cloud recipe, and the exact blocker |
| [Evaluation](evaluation.md) | Every metric, how to reproduce it, and how not to misread it |
| [Attribution](attribution.md) | Dataset licences, dependency licences, trademarks |
| [Handoff report](handoff-report.md) | 20-point evidence-based status: verified vs authored vs not done |
| [AGENTS.md](../AGENTS.md) | Rules and recipes for changing this codebase safely |

## Model cards

| Model | Card |
|---|---|
| `msdd-cls-v1` — vision defect classifier | [vision-defect-classifier.md](model-cards/vision-defect-classifier.md) |
| `orbit-anomaly-v1` — anomaly screening | [anomaly-screening.md](model-cards/anomaly-screening.md) |
| `orbit-idf-hashing-768-v1` — retrieval embedder | [retrieval-embedder.md](model-cards/retrieval-embedder.md) |

## The three rules these documents follow

1. **Numbers come from artifacts, not memory.** If a metric is quoted here, it exists in a JSON file under `ml/artifacts/` that a script can regenerate.
2. **Unverified is labelled unverified.** "Authored, not executed" is a category used deliberately, especially for Docker and cloud deployment.
3. **Limitations are stated first, not buried.** A model card that only lists strengths is marketing, not documentation.

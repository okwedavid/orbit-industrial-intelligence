# Model card — `orbit-idf-hashing-768-v1`

**Task.** Embed document chunks and queries into a 768-dimensional space for nearest-neighbour retrieval in ORBIT Intelligence (RAG).

| | |
|---|---|
| Model key | `orbit-idf-hashing-768-v1` |
| Version | 1.0 |
| Task type | Text embedding (lexical, IDF-weighted hashing) |
| Framework | Pure Python — no ML runtime dependency |
| Artifact | `ml/artifacts/rag/retrieval_evaluation.json` |
| Status | Active default in the demonstration deployment |

## What it is

A deterministic, offline text embedder. It hashes word unigrams, word bigrams and character 4-grams into a fixed 768-dimensional signed vector, then weights each token by its **inverse document frequency** in the organisation's corpus before L2-normalising.

It was chosen deliberately over a neural embedder for this build:

- **No model download, no GPU, no network call at query time.** The deployment target is a plant with intermittent connectivity.
- **Deterministic.** The same text always maps to the same vector, which makes retrieval debuggable and evaluation reproducible.
- **No third-party weight licence.** Nothing to attribute, nothing to restrict.

## What it is not

- **Not semantic.** It matches terms, not meanings. A query using "hydraulic leak" will not retrieve a passage that only says "fluid escape" — unless those character n-grams overlap.
- **Not a general-purpose embedder.** It is a pragmatic lexical baseline. `OpenAIEmbedder` is available in the same interface for deployments that want semantic retrieval and can accept the network and cost.

## Method

```
tokens = word unigrams (weight 1.0)
       + char 4-grams for words longer than 3 chars (weight 0.30)
       + adjacent-word bigrams (weight 1.4)

idf(t) = log((1 + N) / (1 + df(t))) + 1      # smoothed, capped at 4.0
v[h(t) mod 768] += ±1 · weight(t) · idf(t)   # sign from hash bit 31
v = v / ||v||
```

The IDF table is rebuilt from the organisation's indexed chunks on every ingestion and by the scheduler's `doc_reindex` job. Because embeddings depend on the corpus, all chunks are re-embedded on change. This is fine at the current scale (hundreds of chunks) and is the documented reason a learned embedder is the upgrade path for large libraries.

## Evaluation

Source: `ml/artifacts/rag/retrieval_evaluation.json`. Labelled set of **12 questions** over the four-document demo corpus (12 chunks), gold label = the document that must rank first.

| Embedder | hit@1 | MRR@5 | nDCG@5 |
|---|---|---|---|
| `orbit-hashing-768-v1` (no IDF, previous default) | 0.92 | 0.944 | 0.716 |
| **`orbit-idf-hashing-768-v1` (shipped)** | **0.92** | **0.958** | **0.792** |

The IDF weighting lifted MRR from 0.944 to 0.958 and nDCG from 0.716 to 0.792 at the same hit@1. In free-text probing during development, IDF weighting was what moved the correct document to rank 1 for questions like *"How do I detect a hydraulic leak on the press?"* — the unweighted embedder ranked the pump manual above the press procedure because common words dominated.

## Limitations

1. **Small evaluation.** n = 12 questions on a fictional 4-document corpus. These numbers describe ranking on the demo library. They must not be cited as general enterprise-RAG accuracy.
2. **Lexical only.** Paraphrase, synonymy and cross-language queries will underperform a neural embedder.
3. **Corpus-dependent.** IDF weights are per-organisation; a new organisation starts with an unweighted embedder until its first ingestion completes a rebuild.
4. **768 dimensions are hashed, not learned** — collisions are possible and increase as the vocabulary grows.
5. **No multilingual support** beyond what character n-grams happen to capture.

## Refusal behaviour (system-level, not the embedder)

Retrieval is only half the contract. The assistant refuses when the best retrieved similarity is below `ASSISTANT_MIN_SIMILARITY` (default 0.12) or when no chunk clears it, returning an explicit "insufficient evidence" answer. This is what prevents the system from producing confident nonsense when the corpus does not cover the question. Verified by `test_refuses_question_outside_corpus` and `test_empty_org_refuses_everything`.

## Reproducibility

```bash
python -m ml.evaluation.evaluate_retrieval
```

## Attribution

No third-party model weights. Evaluation corpus is ORBIT's own fictional demonstration documents.

"""Retrieval evaluation for ORBIT Intelligence (RAG).

Runs a small labelled question set against the seeded demonstration corpus and
reports standard IR metrics for the two embedders ORBIT ships. This is an
honest, small-corpus evaluation (n=12 questions, 4 documents, 12 chunks): the
numbers indicate ranking behaviour on the demo library, not general
enterprise-RAG performance.

Usage:  python -m ml.evaluation.evaluate_retrieval
Output: ml/artifacts/rag/retrieval_evaluation.json
"""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import math

from app.ml.embeddings import HashingEmbedder, IdfHashingEmbedder

ARTIFACT = Path(__file__).resolve().parents[1] / "artifacts" / "rag" / "retrieval_evaluation.json"

# Gold labels: question -> document title fragment that MUST be ranked first.
QUESTIONS: list[tuple[str, str]] = [
    ("How do I detect a hydraulic leak on the press?", "Hydraulic Press H-450"),
    ("What is the routine inspection interval for the CP-200 pump?", "Centrifugal Coolant Pump CP-200"),
    ("What should I do when a vision inspection fails?", "Vision Inspection"),
    ("At what vibration level should the pump be taken offline?", "Centrifugal Coolant Pump CP-200"),
    ("What causes premature tool wear on the CNC spindle?", "CNC Spindle S-08"),
    ("Which signals indicate a leaking hydraulic cylinder?", "Hydraulic Press H-450"),
    ("How long should oil samples be kept?", "Centrifugal Coolant Pump CP-200"),
    ("Who must approve a rework decision on a failed part?", "Vision Inspection"),
    ("What lubricant is specified for the spindle bearings?", "CNC Spindle S-08"),
    ("How often should the press relief valve be verified?", "Hydraulic Press H-450"),
    ("What happens to parts that fail a vision inspection?", "Vision Inspection"),
    ("What is a normal spindle runout reading?", "CNC Spindle S-08"),
]


def load_chunks() -> list[tuple[str, str]]:
    """(document_title, chunk_text) pairs straight from the seeded database."""
    from app.db.models import Document, DocumentChunk
    from app.db.session import SessionLocal
    from sqlalchemy import select

    db = SessionLocal()
    rows = db.execute(
        select(Document.title, DocumentChunk.content)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(Document.status == "indexed")
    ).all()
    db.close()
    return [(r[0], r[1]) for r in rows]


def rank(embedder, chunk_vecs, qvec) -> list[int]:
    sims = [sum(a * b for a, b in zip(qvec, cv, strict=False)) for cv in chunk_vecs]
    return sorted(range(len(sims)), key=lambda i: sims[i], reverse=True)


def evaluate(name: str, embedder, chunks) -> dict:
    titles = [c[0] for c in chunks]
    vecs = embedder.embed_batch([c[1] for c in chunks])
    hits_at = {1: 0, 3: 0, 5: 0}
    mrr = 0.0
    ndcg = 0.0
    per_q = []
    for q, gold in QUESTIONS:
        order = rank(embedder, vecs, embedder.embed(q))
        rel = [1 if gold in titles[i] else 0 for i in order]
        for k in hits_at:
            hits_at[k] += rel[0] if k >= 1 else 0
        # precision@1 / hit checks
        first_hit = rel.index(1) + 1 if any(rel) else None
        mrr += (1.0 / first_hit) if first_hit else 0.0
        dcg = sum(r / math.log2(i + 2) for i, r in enumerate(rel[:5]))
        ideal = sorted(rel, reverse=True)[:5]
        idcg = sum(r / math.log2(i + 2) for i, r in enumerate(ideal))
        ndcg += (dcg / idcg) if idcg else 0.0
        per_q.append({"question": q, "first_relevant_rank": first_hit, "reciprocal_rank": round(1.0 / first_hit, 3) if first_hit else 0.0})
    n = len(QUESTIONS)
    return {
        "embedder": name,
        "n_questions": n,
        "hit_rate@1": round(hits_at[1] / n, 4),
        "mrr@5": round(mrr / n, 4),
        "ndcg@5": round(ndcg / n, 4),
        "per_question": per_q,
    }


def main() -> int:
    chunks = load_chunks()
    if not chunks:
        print("No indexed chunks. Run: python -m app.seed")
        return 1
    results = {
        "generated_at": datetime.now(UTC).isoformat(),
        "corpus": {"documents_chunks": len(chunks)},
        "caveat": (
            "Small labelled set (n=12) over a fictional 4-document demo corpus, 12 chunks. "
            "Metrics describe ranking on this demo library only and must not be quoted "
            "as general enterprise-RAG accuracy. Expand the labelled set before citing."
        ),
        "embedders": [
            evaluate("orbit-hashing-768-v1", HashingEmbedder(), chunks),
            evaluate("orbit-idf-hashing-768-v1", IdfHashingEmbedder(IdfHashingEmbedder.fit_idf([c[1] for c in chunks])), chunks),
        ],
    }
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(results, indent=2))
    for e in results["embedders"]:
        print(f"{e['embedder']:28s} hit@1={e['hit_rate@1']:.2f}  MRR@5={e['mrr@5']:.3f}  nDCG@5={e['ndcg@5']:.3f}")
    print(f"wrote {ARTIFACT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

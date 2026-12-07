"""Deterministic, dependency-free text embedding for ORBIT Intelligence.

`HashingEmbedder` maps text to a fixed 768-dim vector using signed hashing of
word unigrams, bigrams and character 4-grams, then L2-normalises.

`IdfHashingEmbedder` adds corpus IDF weighting: tokens that appear in many
chunks (e.g. "the", "document") are down-weighted, which materially improves
ranking on small maintenance corpora. The IDF table is fitted at ingestion time
and stored with the deployment (rebuilt on startup from document_chunks).

Both are lexical, not semantic, embedders. RAG quality is measured and reported
in docs/evaluation.md; `OpenAIEmbedder` is available for deployments that
configure a key, and the provider name is recorded on every document so
retrieval is fully traceable.
"""
from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache

DIM = 768
_WORD = re.compile(r"[a-z0-9]+")


def _hash32(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode(), digest_size=4).digest(), "big")


def _tokens(text: str) -> list[tuple[str, float]]:
    tokens = _WORD.findall(text.lower())
    grams: list[tuple[str, float]] = [(w, 1.0) for w in tokens]
    for w in tokens:
        if len(w) > 3:
            for i in range(len(w) - 3):
                grams.append((w[i:i + 4], 0.30))
    grams += [(f"{a}_{b}", 1.4) for a, b in zip(tokens, tokens[1:], strict=False)]
    return grams


def _normalise(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class HashingEmbedder:
    name = "orbit-hashing-768-v1"

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        for tok, weight in _tokens(text):
            h = _hash32(tok)
            vec[h % DIM] += (1.0 if (h >> 31) & 1 else -1.0) * weight
        return _normalise(vec)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


class IdfHashingEmbedder(HashingEmbedder):
    """Hashing embedder with corpus IDF weighting (scikit-style smooth IDF)."""

    name = "orbit-idf-hashing-768-v1"

    def __init__(self, idf: dict[str, float] | None = None) -> None:
        self.idf = idf or {}
        self.default_idf = 1.0

    @staticmethod
    def fit_idf(texts: list[str]) -> dict[str, float]:
        n = len(texts)
        df: dict[str, int] = {}
        for t in texts:
            seen = {tok for tok, _w in _tokens(t)}
            for tok in seen:
                df[tok] = df.get(tok, 0) + 1
        return {tok: math.log((1 + n) / (1 + d)) + 1.0 for tok, d in df.items()}

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        for tok, weight in _tokens(text):
            h = _hash32(tok)
            idf = self.idf.get(tok, self.default_idf)
            # cap IDF so a rare typo cannot dominate an otherwise strong match
            idf = min(idf, 4.0)
            vec[h % DIM] += (1.0 if (h >> 31) & 1 else -1.0) * weight * idf
        return _normalise(vec)


class OpenAIEmbedder:
    def __init__(self, api_key: str, model: str = "text-embedding-3-small") -> None:
        self.api_key = api_key
        self.model = model
        self.name = f"openai:{model}"

    def embed(self, text: str) -> list[float]:
        import json
        import urllib.request

        req = urllib.request.Request(
            "https://api.openai.com/v1/embeddings",
            data=json.dumps({"model": self.model, "input": text, "dimensions": DIM}).encode(),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            return json.loads(resp.read())["data"][0]["embedding"]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


@lru_cache
def get_embedder(provider: str = "extractive", api_key: str = "", idf_version: str = "0"):
    """Return a cached embedder.

    `idf_version` busts the cache when the deployment rebuilds its IDF table.
    """
    if provider == "openai" and api_key:
        return OpenAIEmbedder(api_key)
    idf = _load_idf()
    return IdfHashingEmbedder(idf) if idf else HashingEmbedder()


def _idf_cache_path():
    from pathlib import Path

    from app.core.config import settings

    return Path(settings.storage_root) / "idf.json"


def _load_idf() -> dict[str, float] | None:
    import json

    p = _idf_cache_path()
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            return None
    return None


def rebuild_idf(db) -> int:
    """Recompute the IDF table from all indexed chunks and persist it."""
    import json

    from sqlalchemy import select

    from app.db.models import DocumentChunk

    chunks = db.scalars(select(DocumentChunk.content)).all()
    if not chunks:
        return 0
    idf = IdfHashingEmbedder.fit_idf(list(chunks))
    p = _idf_cache_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(idf))
    get_embedder.cache_clear()
    return len(idf)

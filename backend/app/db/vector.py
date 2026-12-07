"""pgvector column type with a deterministic, dependency-free fallback.

Production uses PostgreSQL + pgvector (see docker-compose / README). For the
rare case somebody runs against a Postgres without the extension, the service
layer refuses to start RAG instead of silently degrading.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator, UserDefinedType

EMBEDDING_DIM = 768


class Vector768(UserDefinedType):
    """Minimal pgvector wrapper: emits `vector(768)` DDL and binds as text."""

    cache_ok = True

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self.dim = dim

    def get_col_spec(self, **kw: Any) -> str:
        return f"vector({self.dim})"

    def bind_processor(self, dialect: Any):
        import json

        def process(value: list[float] | None) -> str | None:
            if value is None:
                return None
            return json.dumps([float(x) for x in value])

        return process

    def result_processor(self, dialect: Any, coltype: Any):
        import json

        def process(value: Any) -> list[float] | None:
            if value is None:
                return None
            if isinstance(value, str):
                return json.loads(value)
            return list(value)

        return process


class TextEmbeddingFallback(TypeDecorator):
    """Unused unless embeddings must be stored as text (documented fallback)."""

    impl = Text
    cache_ok = True

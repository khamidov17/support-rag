"""Embedder interface, local fastembed implementation and a deterministic fake for tests."""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol, runtime_checkable

from .config import get_settings

# bge retrieval models want this instruction on queries only (never on documents).
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@runtime_checkable
class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbedder:
    """BAAI/bge-small-en-v1.5 (384 dims), local ONNX, L2-normalised vectors."""

    def __init__(self, model_name: str | None = None, query_prefix: str | None = None):
        from fastembed import TextEmbedding

        self.model_name = model_name or get_settings().embedding_model
        self._model = TextEmbedding(self.model_name)
        self.query_prefix = (
            query_prefix
            if query_prefix is not None
            else (BGE_QUERY_PREFIX if "bge" in self.model_name.lower() else "")
        )
        self.dim = len(next(iter(self._model.embed(["dim probe"]))))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._model.embed([self.query_prefix + text]))).tolist()


class FakeEmbedder:
    """Deterministic hashed bag-of-words embedder: texts sharing words are cosine-similar."""

    def __init__(self, dim: int = 384):
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in re.findall(r"\w+", text.lower()):
            h = int.from_bytes(hashlib.md5(tok.encode()).digest()[:8], "big")
            v[h % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


@lru_cache
def get_embedder() -> Embedder:
    return FastEmbedEmbedder()

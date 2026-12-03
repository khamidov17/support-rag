from __future__ import annotations

import time

from ..config import get_settings
from ..embeddings import Embedder
from ..types import Hit
from . import rerank as rerank_mod
from .fusion import rrf
from .keyword import search_keyword
from .vector import search_vector


def search_with_timings(
    query: str,
    strategy: str,
    k: int = 8,
    rerank: bool = True,
    candidates: int | None = None,
    embedder: Embedder | None = None,
) -> tuple[list[Hit], dict[str, float]]:
    """Same as `search`, also returning {"keyword_ms", "vector_ms", "rerank_ms", "top_vector"}."""
    if candidates is None:
        candidates = get_settings().candidates
    t0 = time.perf_counter()
    kw = search_keyword(query, strategy, candidates)
    t1 = time.perf_counter()
    vec = search_vector(query, strategy, candidates, embedder=embedder)
    t2 = time.perf_counter()
    fused = rrf([kw, vec], k=60, limit=candidates)
    rerank_ms = 0.0
    if rerank:
        t3 = time.perf_counter()
        hits = rerank_mod.rerank(query, fused, k=k)
        rerank_ms = (time.perf_counter() - t3) * 1000
    else:
        hits = fused[:k]
    return hits, {
        "keyword_ms": (t1 - t0) * 1000,
        "vector_ms": (t2 - t1) * 1000,
        "rerank_ms": rerank_ms,
        "top_vector": vec[0].score if vec else 0.0,  # cosine similarity of the best vector hit
    }


def search(
    query: str,
    strategy: str,
    k: int = 8,
    rerank: bool = True,
    candidates: int | None = None,
    embedder: Embedder | None = None,
) -> list[Hit]:
    """Hybrid: RRF(top-`candidates` keyword + vector), then optional cross-encoder rerank to k.
    Without rerank returns the top-k by RRF score."""
    return search_with_timings(query, strategy, k, rerank, candidates, embedder)[0]

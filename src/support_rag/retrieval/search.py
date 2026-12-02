from __future__ import annotations

from ..types import Hit


def search(
    query: str,
    strategy: str,
    k: int = 8,
    rerank: bool = True,
    candidates: int = 40,
) -> list[Hit]:
    """Hybrid: RRF(top-`candidates` keyword + vector), then optional cross-encoder rerank to k.
    Without rerank returns the top-k by RRF score."""
    raise NotImplementedError

from __future__ import annotations

from ..types import Hit


def rerank(query: str, hits: list[Hit], k: int = 8) -> list[Hit]:
    """Cross-encoder (fastembed TextCrossEncoder, settings.rerank_model). Returns top-k hits
    with `score` replaced by the rerank score, sorted descending."""
    raise NotImplementedError

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

from ..config import get_settings
from ..types import Hit


@lru_cache
def _get_model(name: str):
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(model_name=name)


def _passage(h: Hit) -> str:
    return f"{h.title} > {h.heading_path}\n{h.text}" if h.heading_path else f"{h.title}\n{h.text}"


def rerank(query: str, hits: list[Hit], k: int = 8) -> list[Hit]:
    """Cross-encoder (fastembed TextCrossEncoder, settings.rerank_model). Returns top-k hits
    with `score` replaced by the rerank score, sorted descending."""
    if not hits:
        return []
    model = _get_model(get_settings().rerank_model)
    scores = list(model.rerank(query, [_passage(h) for h in hits]))
    out = [replace(h, score=float(s)) for h, s in zip(hits, scores, strict=True)]
    out.sort(key=lambda h: -h.score)  # stable: ties keep the fused order
    return out[:k]

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

from ..config import get_settings
from ..types import Hit


@lru_cache
def _get_model(name: str, threads: int | None = None):
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    return TextCrossEncoder(model_name=name, threads=threads)


def _passage(h: Hit, max_chars: int) -> str:
    head = f"{h.title} > {h.heading_path}" if h.heading_path else h.title
    return f"{head}\n{h.text[:max_chars]}"


def rerank(query: str, hits: list[Hit], k: int = 8) -> list[Hit]:
    """Cross-encoder (fastembed TextCrossEncoder, settings.rerank_model). Returns top-k hits
    with `score` replaced by the rerank score, sorted descending."""
    if not hits:
        return []
    cfg = get_settings()
    model = _get_model(cfg.rerank_model, cfg.rerank_threads)
    passages = [_passage(h, cfg.rerank_max_chars) for h in hits]
    scores = list(model.rerank(query, passages, batch_size=8))
    out = [replace(h, score=float(s)) for h, s in zip(hits, scores, strict=True)]
    out.sort(key=lambda h: -h.score)  # stable: ties keep the fused order
    return out[:k]

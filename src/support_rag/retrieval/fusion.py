from __future__ import annotations

from dataclasses import replace

from ..types import Hit


def rrf(rankings: list[list[Hit]], k: int = 60, limit: int | None = None) -> list[Hit]:
    """Reciprocal Rank Fusion over several ranked lists (dedupe by chunk_id, score = RRF sum,
    keep keyword_rank / vector_rank from the inputs)."""
    merged: dict[int, Hit] = {}
    scores: dict[int, float] = {}
    order: dict[int, int] = {}  # first-seen order, for deterministic tie-breaks
    for ranking in rankings:
        for pos, h in enumerate(ranking, start=1):
            scores[h.chunk_id] = scores.get(h.chunk_id, 0.0) + 1.0 / (k + pos)
            cur = merged.get(h.chunk_id)
            if cur is None:
                merged[h.chunk_id] = replace(h)
                order[h.chunk_id] = len(order)
            else:
                if cur.keyword_rank is None:
                    cur.keyword_rank = h.keyword_rank
                if cur.vector_rank is None:
                    cur.vector_rank = h.vector_rank
    out = []
    for cid, h in merged.items():
        h.score = scores[cid]
        out.append(h)
    out.sort(key=lambda h: (-h.score, order[h.chunk_id]))
    return out[:limit] if limit is not None else out

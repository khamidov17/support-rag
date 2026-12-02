from __future__ import annotations

from ..types import Hit


def rrf(rankings: list[list[Hit]], k: int = 60, limit: int | None = None) -> list[Hit]:
    """Reciprocal Rank Fusion over several ranked lists (dedupe by chunk_id, score = RRF sum,
    keep keyword_rank / vector_rank from the inputs)."""
    raise NotImplementedError

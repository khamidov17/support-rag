from __future__ import annotations

from ..types import Hit


def search_keyword(query: str, strategy: str, limit: int = 40) -> list[Hit]:
    """websearch_to_tsquery + ts_rank_cd over chunks.tsv, filtered by strategy.
    Hit.keyword_rank is 1-based; score is ts_rank_cd."""
    raise NotImplementedError

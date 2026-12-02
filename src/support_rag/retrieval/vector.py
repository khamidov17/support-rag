from __future__ import annotations

from ..embeddings import Embedder
from ..types import Hit


def search_vector(
    query: str, strategy: str, limit: int = 40, embedder: Embedder | None = None
) -> list[Hit]:
    """Cosine search (embedding <=> query). Hit.vector_rank is 1-based; score = 1 - distance."""
    raise NotImplementedError

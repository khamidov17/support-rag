"""parse -> chunk(strategy) -> embed -> upsert."""

from __future__ import annotations

from ..embeddings import Embedder
from ..types import Document
from .chunkers import STRATEGIES


def ingest_document(
    doc: Document,
    strategies: tuple[str, ...] | list[str] = STRATEGIES,
    embedder: Embedder | None = None,
    database_url: str | None = None,
) -> dict[str, int]:
    """Upsert the document, replace its chunks for each strategy, return {strategy: n_chunks}.
    Skips re-embedding when content_hash is unchanged. Flags injection risk per chunk."""
    raise NotImplementedError


def ingest_file(filename: str, data: bytes, **kwargs) -> str:
    """parse_file + ingest_document; returns the document id."""
    raise NotImplementedError


def delete_document(doc_id: str, database_url: str | None = None) -> bool:
    raise NotImplementedError

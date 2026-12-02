"""Chunking strategies: fixed | recursive | semantic.

Implementations are expected to wrap chonkie's TokenChunker (fixed), RecursiveChunker
(recursive) and SemanticChunker (semantic). SemanticChunker takes a
`chonkie.embeddings.BaseEmbeddings`; pass a small adapter around our `Embedder`
(bge-small) rather than letting chonkie download its own default model.
"""

from __future__ import annotations

from ..embeddings import Embedder
from ..types import Chunk, Document

STRATEGIES = ("fixed", "recursive", "semantic")


def chunk_fixed(doc: Document, size: int = 400, overlap: int = 60) -> list[Chunk]:
    raise NotImplementedError


def chunk_recursive(doc: Document, max_tokens: int = 400) -> list[Chunk]:
    raise NotImplementedError


def chunk_semantic(
    doc: Document,
    embedder: Embedder | None = None,
    percentile: float = 90.0,
    min_tokens: int = 100,
    max_tokens: int = 500,
) -> list[Chunk]:
    raise NotImplementedError


def chunk_document(doc: Document, strategy: str, embedder: Embedder | None = None) -> list[Chunk]:
    """Dispatch on strategy id; ordinals start at 0, chunks have no embedding yet."""
    raise NotImplementedError

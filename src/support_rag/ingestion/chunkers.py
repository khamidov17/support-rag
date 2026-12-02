"""Chunking strategies: fixed | recursive | semantic (wrapping chonkie 1.7).

All chunkers return `Chunk`s with char_start/char_end (offsets into `doc.content`),
token_count (tiktoken cl100k approximation), ordinal from 0 and `metadata.embed_text`
(title + heading_path + text; what should be embedded). `text` itself stays verbatim.
"""

from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
import tiktoken
from chonkie import RecursiveChunker, SemanticChunker, TokenChunker
from chonkie.embeddings import BaseEmbeddings
from chonkie.types import RecursiveLevel, RecursiveRules

from ..embeddings import Embedder
from ..types import Chunk, Document

STRATEGIES = ("fixed", "recursive", "semantic")


@lru_cache
def _enc() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(_enc().encode(text, disallowed_special=()))


# ------------------------------------------------------------------ headings


_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")


def heading_index(content: str) -> list[tuple[int, int, str]]:
    """[(char_pos, level, title)] for markdown ATX headings outside code fences."""
    out: list[tuple[int, int, str]] = []
    pos = 0
    in_fence = False
    for line in content.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        elif not in_fence:
            m = _HEADING_RE.match(line)
            if m:
                out.append((pos, len(m.group(1)), m.group(2).strip()))
        pos += len(line) + 1
    return out


def heading_path_at(headings: list[tuple[int, int, str]], pos: int) -> str:
    """'H1 > H2 > H3' of the headings in force at char offset `pos`."""
    stack: list[tuple[int, str]] = []
    for hp, level, title in headings:
        if hp > pos:
            break
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
    return " > ".join(t for _, t in stack)


def _embed_text(title: str, heading_path: str, text: str) -> str:
    head = [title] if title else []
    if heading_path and heading_path != title:
        head.append(heading_path)
    return "\n".join(head + ["", text]) if head else text


def _build(
    doc: Document, strategy: str, raw: list[tuple[int, int]], with_headings: bool = False
) -> list[Chunk]:
    headings = heading_index(doc.content) if with_headings else []
    chunks: list[Chunk] = []
    for start, end in raw:
        text = doc.content[start:end]
        if not text.strip():
            continue
        lead = len(text) - len(text.lstrip())
        hp = heading_path_at(headings, start + lead) if with_headings else ""
        chunks.append(
            Chunk(
                document_id=doc.id,
                strategy=strategy,
                ordinal=len(chunks),
                text=text,
                heading_path=hp,
                char_start=start,
                char_end=end,
                token_count=count_tokens(text),
                metadata={"embed_text": _embed_text(doc.title, hp, text.strip())},
            )
        )
    return chunks


def _spans(doc: Document, pieces) -> list[tuple[int, int]]:
    """chonkie chunks -> (start, end) verified against the content (fallback: search)."""
    spans, cursor = [], 0
    for p in pieces:
        s, e = p.start_index, p.end_index
        if doc.content[s:e] != p.text:
            s = doc.content.find(p.text, cursor)
            if s < 0:
                continue
            e = s + len(p.text)
        spans.append((s, e))
        cursor = max(cursor, s + 1)
    return spans


# ------------------------------------------------------------------ fixed


def chunk_fixed(doc: Document, size: int = 400, overlap: int = 60) -> list[Chunk]:
    ch = TokenChunker(tokenizer=_enc(), chunk_size=size, chunk_overlap=overlap)
    return _build(doc, "fixed", _spans(doc, ch.chunk(doc.content)))


# ------------------------------------------------------------------ recursive


def _markdown_rules() -> RecursiveRules:
    return RecursiveRules(
        levels=[
            RecursiveLevel(delimiters=["\n# ", "\n## ", "\n### ", "\n#### "], include_delim="next"),
            RecursiveLevel(delimiters=["\n\n", "\r\n", "\n"], include_delim="prev"),
            RecursiveLevel(delimiters=[". ", "! ", "? "], include_delim="prev"),
            RecursiveLevel(whitespace=True),
            RecursiveLevel(),
        ]
    )


def chunk_recursive(doc: Document, max_tokens: int = 400) -> list[Chunk]:
    ch = RecursiveChunker(tokenizer=_enc(), chunk_size=max_tokens, rules=_markdown_rules())
    return _build(doc, "recursive", _spans(doc, ch.chunk(doc.content)), with_headings=True)


# ------------------------------------------------------------------ semantic


class EmbedderAdapter(BaseEmbeddings):
    """chonkie BaseEmbeddings around our Embedder (batched through embed_documents)."""

    def __init__(self, embedder: Embedder):
        super().__init__()
        self._e = embedder

    def embed(self, text: str) -> np.ndarray:
        return np.asarray(self._e.embed_documents([text])[0], dtype=np.float32)

    def embed_batch(self, texts: list[str]) -> list[np.ndarray]:
        if not texts:
            return []
        return [np.asarray(v, dtype=np.float32) for v in self._e.embed_documents(texts)]

    @property
    def dimension(self) -> int:
        return self._e.dim

    def get_tokenizer(self):
        return _enc()


class _PercentileSemanticChunker(SemanticChunker):
    """chonkie SemanticChunker with percentile breakpoints and min/max token bounds.

    chonkie 1.7 picks split points with a Savitzky-Golay filter; here a boundary is placed
    wherever the cosine distance between the sentence window and the next sentence is above
    the `percentile` of that document's distances. Undersized groups are merged into a
    neighbour, oversized ones are split on sentence boundaries."""

    def __init__(self, embedding_model, percentile: float, min_tokens: int, max_tokens: int):
        super().__init__(embedding_model=embedding_model, chunk_size=max_tokens)
        self.percentile = percentile
        self.min_tokens = min_tokens

    def _get_split_indices(self, similarities):
        sims = np.asarray(similarities, dtype=np.float64)
        if sims.size == 0:
            return []
        dist = 1.0 - sims
        cut = np.percentile(dist, self.percentile)
        idx = [int(i) + self.similarity_window for i in np.where(dist > cut)[0]]
        return [0, *idx, len(sims) + self.similarity_window]

    def _split_groups(self, groups):
        merged: list[list] = []
        for g in groups:
            toks = sum(s.token_count for s in g)
            if (
                merged
                and sum(s.token_count for s in merged[-1]) < self.min_tokens
                and (sum(s.token_count for s in merged[-1]) + toks <= self.chunk_size)
            ):
                merged[-1] = merged[-1] + g
            else:
                merged.append(g)
        # trailing undersized group -> previous one if it fits
        if len(merged) > 1 and sum(s.token_count for s in merged[-1]) < self.min_tokens:
            if sum(s.token_count for g in merged[-2:] for s in g) <= self.chunk_size:
                merged[-2] = merged[-2] + merged.pop()
        return super()._split_groups(merged)


def chunk_semantic(
    doc: Document,
    embedder: Embedder | None = None,
    percentile: float = 90.0,
    min_tokens: int = 100,
    max_tokens: int = 500,
) -> list[Chunk]:
    if embedder is None:
        from ..embeddings import get_embedder

        embedder = get_embedder()
    ch = _PercentileSemanticChunker(EmbedderAdapter(embedder), percentile, min_tokens, max_tokens)
    return _build(doc, "semantic", _spans(doc, ch.chunk(doc.content)))


def chunk_document(doc: Document, strategy: str, embedder: Embedder | None = None) -> list[Chunk]:
    """Dispatch on strategy id; ordinals start at 0, chunks have no embedding yet."""
    if strategy == "fixed":
        return chunk_fixed(doc)
    if strategy == "recursive":
        return chunk_recursive(doc)
    if strategy == "semantic":
        return chunk_semantic(doc, embedder)
    raise ValueError(f"unknown chunking strategy: {strategy!r}")

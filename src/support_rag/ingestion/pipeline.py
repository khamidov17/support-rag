"""parse -> chunk(strategy) -> embed -> upsert."""

from __future__ import annotations

import json
import logging

import psycopg

from ..config import get_settings
from ..embeddings import Embedder
from ..types import Chunk, Document
from .chunkers import STRATEGIES, chunk_document
from .parsers import parse_file

log = logging.getLogger(__name__)

EMBED_BATCH = 64


def _scan(text: str) -> list[str]:
    try:
        from ..answer.guard import scan_injection

        return list(scan_injection(text))
    except NotImplementedError:
        return []


def _annotate(doc: Document, chunks: list[Chunk]) -> None:
    pages = doc.metadata.get("pages") if doc.source_type == "pdf" else None
    for c in chunks:
        c.metadata["injection_risk"] = _scan(c.text)
        if pages:
            hit = [
                p["page"]
                for p in pages
                if p["char_start"] < c.char_end and p["char_end"] > c.char_start
            ]
            c.metadata["pages"] = hit


def _embed(embedder: Embedder, chunks: list[Chunk]) -> None:
    texts = [c.metadata.get("embed_text") or c.text for c in chunks]
    for i in range(0, len(texts), EMBED_BATCH):
        vecs = embedder.embed_documents(texts[i : i + EMBED_BATCH])
        for c, v in zip(chunks[i : i + EMBED_BATCH], vecs, strict=True):
            c.embedding = list(v)


def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


def _insert_chunks(conn: psycopg.Connection, chunks: list[Chunk]) -> None:
    with (
        conn.cursor() as cur,
        cur.copy(
            "COPY chunks (document_id, strategy, ordinal, text, heading_path, char_start, "
            "char_end, "
            "token_count, embedding, metadata) FROM STDIN"
        ) as cp,
    ):
        for c in chunks:
            cp.write_row(
                (
                    c.document_id,
                    c.strategy,
                    c.ordinal,
                    c.text,
                    c.heading_path,
                    c.char_start,
                    c.char_end,
                    c.token_count,
                    _vec(c.embedding or []),
                    json.dumps(c.metadata),
                )
            )


def ingest_document(
    doc: Document,
    strategies: tuple[str, ...] | list[str] = STRATEGIES,
    embedder: Embedder | None = None,
    database_url: str | None = None,
    force: bool = False,
) -> dict[str, int]:
    """Upsert the document, replace its chunks for each strategy, return {strategy: n_chunks}.
    Skips re-embedding when content_hash is unchanged. Flags injection risk per chunk."""
    url = database_url or get_settings().database_url
    if embedder is None:
        from ..embeddings import get_embedder

        embedder = get_embedder()
    for s in strategies:
        if s not in STRATEGIES:
            raise ValueError(f"unknown chunking strategy: {s!r}")

    with psycopg.connect(url) as conn:
        row = conn.execute("SELECT content_hash FROM documents WHERE id = %s", (doc.id,)).fetchone()
        unchanged = not force and row is not None and row[0] == doc.content_hash
        counts: dict[str, int] = {}
        todo = list(strategies)
        if unchanged:
            have = dict(
                conn.execute(
                    "SELECT strategy, count(*) FROM chunks "
                    "WHERE document_id = %s GROUP BY strategy",
                    (doc.id,),
                ).fetchall()
            )
            todo = [s for s in strategies if not have.get(s)]
            counts = {s: have[s] for s in strategies if have.get(s)}
            if not todo:
                log.info("skip %s (unchanged)", doc.id)
                return {s: counts[s] for s in strategies}

        new: dict[str, list[Chunk]] = {}
        for s in todo:
            chunks = chunk_document(doc, s, embedder)
            _annotate(doc, chunks)
            _embed(embedder, chunks)
            new[s] = chunks

        with conn.transaction():
            conn.execute(
                """INSERT INTO documents (id, source_type, title, url, category, content,
                       content_hash, metadata)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (id) DO UPDATE SET source_type=EXCLUDED.source_type,
                       title=EXCLUDED.title, url=EXCLUDED.url, category=EXCLUDED.category,
                       content=EXCLUDED.content, content_hash=EXCLUDED.content_hash,
                       metadata=EXCLUDED.metadata, updated_at=now()""",
                (
                    doc.id,
                    doc.source_type,
                    doc.title,
                    doc.url,
                    doc.category,
                    doc.content,
                    doc.content_hash,
                    json.dumps(doc.metadata),
                ),
            )
            if not unchanged:  # content changed: drop strategies not requested now as well
                conn.execute("DELETE FROM chunks WHERE document_id = %s", (doc.id,))
            for s, chunks in new.items():
                conn.execute(
                    "DELETE FROM chunks WHERE document_id = %s AND strategy = %s", (doc.id, s)
                )
                _insert_chunks(conn, chunks)
                counts[s] = len(chunks)
    return {s: counts.get(s, 0) for s in strategies}


def ingest_file(filename: str, data: bytes, **kwargs) -> str:
    """parse_file + ingest_document; returns the document id."""
    doc = parse_file(filename, data)
    ingest_document(doc, **kwargs)
    return doc.id


def delete_document(doc_id: str, database_url: str | None = None) -> bool:
    url = database_url or get_settings().database_url
    with psycopg.connect(url, autocommit=True) as conn:
        cur = conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,))
        return cur.rowcount > 0

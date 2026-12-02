"""Dev/test helper: insert documents + chunks directly (no ingestion pipeline needed).

    uv run python -m support_rag.retrieval.dev_seed --limit 10
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import yaml
from psycopg.types.json import Jsonb

from ..answer.guard import scan_injection
from ..db import get_pool
from ..embeddings import Embedder

ARTICLES = Path(__file__).resolve().parents[3] / "data" / "corpus" / "articles"


def paragraph_chunks(body: str, max_chars: int = 1200) -> list[tuple[str, str]]:
    """Simple chunker: returns [(heading_path, text)], paragraphs grouped under headings."""
    stack: list[tuple[int, str]] = []
    cur: list[str] = []
    out: list[tuple[str, str]] = []

    def path() -> str:
        return " > ".join(t for _, t in stack)

    def flush() -> None:
        if cur:
            out.append((path(), "\n\n".join(cur)))
            cur.clear()

    for para in re.split(r"\n\s*\n", body.strip()):
        m = re.match(r"^(#{1,6})\s+(.*)", para)
        if m:
            flush()
            level = len(m.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, m.group(2).strip()))
            rest = para[m.end() :].strip()
            if rest:
                cur.append(rest)
            continue
        if cur and sum(len(c) for c in cur) + len(para) > max_chars:
            flush()
        cur.append(para)
    flush()
    return out


def insert_document(
    doc_id: str,
    title: str,
    chunks: list[tuple[str, str]] | list[tuple[str, str, dict]],
    embedder: Embedder,
    strategy: str = "recursive",
    category: str = "",
    source_type: str = "article",
    scan: bool = True,
) -> list[int]:
    """Upsert a document and replace its chunks for `strategy`. chunks = (heading_path, text[,
    metadata]). Returns chunk ids."""
    rows = []
    for c in chunks:
        heading, text = c[0], c[1]
        meta = dict(c[2]) if len(c) > 2 else {}
        meta.setdefault("embed_text", f"{title} > {heading}\n{text}" if heading else text)
        if scan:
            meta.setdefault("injection_risk", scan_injection(text))
        rows.append((heading, text, meta))
    vecs = embedder.embed_documents([r[2]["embed_text"] for r in rows])
    content = "\n\n".join(r[1] for r in rows)
    ids: list[int] = []
    with get_pool().connection() as conn:
        conn.execute(
            "INSERT INTO documents (id, source_type, title, category, content, content_hash) "
            "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title",
            (doc_id, source_type, title, category, content, str(hash(content))),
        )
        conn.execute(
            "DELETE FROM chunks WHERE document_id = %s AND strategy = %s", (doc_id, strategy)
        )
        for i, ((heading, text, meta), v) in enumerate(zip(rows, vecs, strict=True)):
            r = conn.execute(
                "INSERT INTO chunks (document_id, strategy, ordinal, text, heading_path, "
                "char_start, char_end, token_count, embedding, metadata) "
                "VALUES (%s,%s,%s,%s,%s,0,%s,%s,%s,%s) RETURNING id",
                (doc_id, strategy, i, text, heading, len(text), len(text.split()), v, Jsonb(meta)),
            ).fetchone()
            ids.append(r[0])
    return ids


def seed_articles(
    embedder: Embedder, limit: int = 10, strategy: str = "recursive", directory: Path = ARTICLES
) -> list[str]:
    done: list[str] = []
    for path in sorted(directory.rglob("*.md")):
        if len(done) >= limit:
            break
        raw = path.read_text()
        m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
        meta, body = (yaml.safe_load(m.group(1)), m.group(2)) if m else ({}, raw)
        doc_id = meta.get("id") or str(path.relative_to(directory).with_suffix(""))
        insert_document(
            doc_id,
            meta.get("title", path.stem),
            paragraph_chunks(body),
            embedder,
            strategy,
            meta.get("category", ""),
        )
        done.append(doc_id)
    return done


if __name__ == "__main__":
    from ..embeddings import FastEmbedEmbedder

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--strategy", default="recursive")
    a = ap.parse_args()
    print(seed_articles(FastEmbedEmbedder(), a.limit, a.strategy))

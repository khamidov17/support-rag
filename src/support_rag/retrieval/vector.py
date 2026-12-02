from __future__ import annotations

import logging

from .. import embeddings
from ..db import get_pool
from ..embeddings import Embedder
from ..types import Hit

log = logging.getLogger(__name__)

# Higher ef_search = better recall of the HNSW graph walk (default 40 is below our candidate
# count of 40 once a strategy filter is applied). Capped by pgvector at 1000.
EF_SEARCH = 200

_SQL = """
SELECT c.id, c.document_id, d.title, coalesce(c.heading_path, ''), c.text,
       c.embedding <=> %(v)s::vector AS dist
FROM chunks c JOIN documents d ON d.id = c.document_id
WHERE c.strategy = %(strategy)s AND c.embedding IS NOT NULL
ORDER BY c.embedding <=> %(v)s::vector
LIMIT %(limit)s
"""


def search_vector(
    query: str, strategy: str, limit: int = 40, embedder: Embedder | None = None
) -> list[Hit]:
    """Cosine search (embedding <=> query). Hit.vector_rank is 1-based; score = 1 - distance."""
    if not query.strip():
        return []
    emb = embedder or embeddings.get_embedder()
    qv = emb.embed_query(query)
    with get_pool().connection() as conn, conn.transaction():
        conn.execute(f"SET LOCAL hnsw.ef_search = {max(EF_SEARCH, limit)}")
        try:  # pgvector >= 0.8: keep scanning so the strategy filter can't starve the result
            with conn.transaction():
                conn.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        except Exception:
            log.debug("hnsw.iterative_scan not supported")
        rows = conn.execute(_SQL, {"v": qv, "strategy": strategy, "limit": limit}).fetchall()
    return [
        Hit(
            chunk_id=r[0],
            document_id=r[1],
            title=r[2],
            heading_path=r[3],
            text=r[4],
            score=1.0 - float(r[5]),
            vector_rank=i,
        )
        for i, r in enumerate(rows, start=1)
    ]

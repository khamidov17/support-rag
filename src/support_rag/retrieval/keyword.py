from __future__ import annotations

import re

from ..db import get_pool
from ..types import Hit

_SQL_STRICT = """
SELECT c.id, c.document_id, d.title, coalesce(c.heading_path, ''), c.text,
       ts_rank_cd(c.tsv, q.query) AS score
FROM chunks c
JOIN documents d ON d.id = c.document_id,
     websearch_to_tsquery('english', %(q)s) AS q(query)
WHERE c.strategy = %(strategy)s AND c.tsv @@ q.query
ORDER BY score DESC, c.id
LIMIT %(limit)s
"""

# Fallback: OR of per-term plainto_tsquery (any matching term counts; ranking still by ts_rank_cd).
_SQL_OR = """
SELECT c.id, c.document_id, d.title, coalesce(c.heading_path, ''), c.text,
       ts_rank_cd(c.tsv, q.query) AS score
FROM chunks c
JOIN documents d ON d.id = c.document_id,
     ({or_query}) AS q(query)
WHERE c.strategy = %(strategy)s AND c.tsv @@ q.query
ORDER BY score DESC, c.id
LIMIT %(limit)s
"""

_MAX_TERMS = 16


def _terms(query: str) -> list[str]:
    seen: list[str] = []
    for t in re.findall(r"\w+", query.lower()):
        if len(t) > 1 and t not in seen:
            seen.append(t)
    return seen[:_MAX_TERMS]


def _hits(rows: list[tuple]) -> list[Hit]:
    return [
        Hit(
            chunk_id=r[0],
            document_id=r[1],
            title=r[2],
            heading_path=r[3],
            text=r[4],
            score=float(r[5]),
            keyword_rank=i,
        )
        for i, r in enumerate(rows, start=1)
    ]


def search_keyword(query: str, strategy: str, limit: int = 40) -> list[Hit]:
    """websearch_to_tsquery + ts_rank_cd over chunks.tsv, filtered by strategy.
    Hit.keyword_rank is 1-based; score is ts_rank_cd.

    If the strict (AND) query matches nothing, retries with an OR of the individual terms.
    """
    if not query.strip():
        return []
    with get_pool().connection() as conn:
        rows = conn.execute(_SQL_STRICT, {"q": query, "strategy": strategy, "limit": limit})
        found = rows.fetchall()
        if found:
            return _hits(found)
        terms = _terms(query)
        if not terms:
            return []
        params: dict = {"strategy": strategy, "limit": limit}
        parts = []
        for i, t in enumerate(terms):
            params[f"t{i}"] = t
            parts.append(f"plainto_tsquery('english', %(t{i})s)")
        sql = _SQL_OR.format(or_query="SELECT " + " || ".join(parts))
        return _hits(conn.execute(sql, params).fetchall())

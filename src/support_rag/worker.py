from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import psycopg
from arq.connections import RedisSettings

from .config import get_settings
from .embeddings import Embedder
from .ingestion.parsers import parse_file, parse_url
from .ingestion.pipeline import ingest_document as _ingest

log = logging.getLogger(__name__)


def _set_status(
    url: str,
    job_id: str,
    status: str,
    error: str | None = None,
    document_id: str | None = None,
    finished: bool = False,
) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "UPDATE ingest_jobs SET status = %s, error = %s, "
            "document_id = coalesce(%s, document_id), "
            "finished_at = CASE WHEN %s THEN now() ELSE finished_at END WHERE id = %s",
            (status, error, document_id, finished, job_id),
        )


def run_ingest_job(
    job_id: str,
    path: str | None = None,
    url: str | None = None,
    filename: str | None = None,
    embedder: Embedder | None = None,
    database_url: str | None = None,
) -> str:
    """Synchronous job body: queued -> running -> done | failed (error stored). Returns doc id."""
    db_url = database_url or get_settings().database_url
    _set_status(db_url, job_id, "running")
    try:
        if url:
            doc = parse_url(url)
        elif path:
            p = Path(path)
            doc = parse_file(filename or p.name, p.read_bytes())
        else:
            raise ValueError("job needs a path or a url")
        _ingest(doc, embedder=embedder, database_url=db_url)
    except Exception as e:
        log.exception("ingest job %s failed", job_id)
        _set_status(db_url, job_id, "failed", error=f"{type(e).__name__}: {e}", finished=True)
        raise
    _set_status(db_url, job_id, "done", document_id=doc.id, finished=True)
    return doc.id


async def ingest_document(
    ctx: dict,
    job_id: str,
    filename: str | None = None,
    url: str | None = None,
    path: str | None = None,
) -> str:
    """Ingest one uploaded file (path on shared volume) or URL for all strategies and update
    ingest_jobs (queued -> running -> done/failed)."""
    return await asyncio.to_thread(run_ingest_job, job_id, path, url, filename)


class WorkerSettings:
    functions = [ingest_document]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 4
    job_timeout = 600

from __future__ import annotations

from arq.connections import RedisSettings

from .config import get_settings


async def ingest_document(
    ctx: dict,
    job_id: str,
    filename: str | None = None,
    url: str | None = None,
    path: str | None = None,
) -> str:
    """Ingest one uploaded file (path on shared volume) or URL for all strategies and update
    ingest_jobs. Stub."""
    raise NotImplementedError


class WorkerSettings:
    functions = [ingest_document]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 4
    job_timeout = 600

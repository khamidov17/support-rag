"""Document management endpoints: upload/ingest, jobs, list, delete."""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path, PurePosixPath

import psycopg
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile

from ..config import get_settings
from ..embeddings import Embedder
from ..ingestion.parsers import UnsafeURLError, assert_public_url, parse_file, url_doc_id
from ..ingestion.pipeline import delete_document as _delete
from ..worker import run_ingest_job

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_SUFFIXES = {".md", ".pdf", ".json"}


def upload_dir() -> Path:
    d = os.environ.get("UPLOAD_DIR")
    if d:
        p = Path(d)
    else:
        p = Path("/data/uploads") if Path("/data/uploads").is_dir() else Path("uploads")
    p.mkdir(parents=True, exist_ok=True)
    return p


def embedder_dep() -> Embedder:
    from ..embeddings import get_embedder

    return get_embedder()


def database_url_dep() -> str:
    return get_settings().database_url


def _safe_name(name: str) -> str:
    base = PurePosixPath(name.replace("\\", "/")).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "upload"


@router.post("/documents")
async def upload_document(
    request: Request,
    sync: bool = False,
    embedder: Embedder = Depends(embedder_dep),  # noqa: B008
    db_url: str = Depends(database_url_dep),  # noqa: B008
) -> dict[str, str]:
    """Multipart file (.md/.pdf/.json, <= 10 MB) or JSON {url}. -> {document_id, job_id}.
    `?sync=true` ingests inline instead of enqueueing to arq."""
    ctype = request.headers.get("content-type", "")
    path: str | None = None
    url: str | None = None
    filename: str | None = None
    if ctype.startswith("application/json"):
        body = await request.json()
        url = str(body.get("url", "")).strip() if isinstance(body, dict) else ""
        if not url:
            raise HTTPException(422, 'JSON body must be {"url": "..."}')
        try:
            assert_public_url(url)
        except UnsafeURLError as e:
            raise HTTPException(400, f"URL rejected: {e}") from e
        doc_id = url_doc_id(url)
    else:
        form = await request.form()
        up = form.get("file")
        if not isinstance(up, UploadFile):
            raise HTTPException(422, "multipart field 'file' is required")
        filename = _safe_name(up.filename or "upload")
        if PurePosixPath(filename).suffix.lower() not in ALLOWED_SUFFIXES:
            raise HTTPException(415, "only .md, .pdf and .json files are accepted")
        data = await up.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "file larger than 10 MB")
        try:
            doc_id = parse_file(filename, data).id
        except Exception as e:
            raise HTTPException(400, f"could not parse file: {e}") from e
        stored = upload_dir() / f"{uuid.uuid4().hex}_{filename}"
        stored.write_bytes(data)
        path = str(stored)

    job_id = str(uuid.uuid4())
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO ingest_jobs (id, document_id, status) VALUES (%s, %s, 'queued')",
            (job_id, doc_id),
        )

    if sync:
        try:
            run_ingest_job(
                job_id,
                path=path,
                url=url,
                filename=filename,
                embedder=embedder,
                database_url=db_url,
            )
        except Exception as e:
            raise HTTPException(422, f"ingestion failed: {e}") from e
    else:
        try:
            pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
            try:
                await pool.enqueue_job("ingest_document", job_id, filename, url, path)
            finally:
                await pool.aclose()
        except Exception as e:
            with psycopg.connect(db_url, autocommit=True) as conn:
                conn.execute(
                    "UPDATE ingest_jobs SET status='failed', error=%s, finished_at=now() "
                    "WHERE id=%s",
                    (f"enqueue failed: {e}", job_id),
                )
            raise HTTPException(503, f"could not enqueue job: {e}") from e
    return {"document_id": doc_id, "job_id": job_id}


@router.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    db_url: str = Depends(database_url_dep),  # noqa: B008
) -> dict:
    try:
        uuid.UUID(job_id)
    except ValueError as e:
        raise HTTPException(404, "job not found") from e
    with psycopg.connect(db_url) as conn:
        row = conn.execute(
            "SELECT id, document_id, status, error, created_at, finished_at "
            "FROM ingest_jobs WHERE id = %s",
            (job_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "job not found")
    return {
        "id": str(row[0]),
        "document_id": row[1],
        "status": row[2],
        "error": row[3],
        "created_at": row[4].isoformat(),
        "finished_at": row[5].isoformat() if row[5] else None,
    }


@router.get("/documents")
def list_documents(
    db_url: str = Depends(database_url_dep),  # noqa: B008
) -> list[dict]:
    with psycopg.connect(db_url) as conn:
        rows = conn.execute(
            """SELECT d.id, d.title, d.source_type, d.category, d.url, d.updated_at,
                      coalesce(jsonb_object_agg(c.strategy, c.n)
                        FILTER (WHERE c.strategy IS NOT NULL), '{}'::jsonb)
               FROM documents d
               LEFT JOIN (SELECT document_id, strategy, count(*) n FROM chunks
                          GROUP BY 1, 2) c ON c.document_id = d.id
               GROUP BY d.id ORDER BY d.id"""
        ).fetchall()
    return [
        {
            "id": r[0],
            "title": r[1],
            "source_type": r[2],
            "category": r[3],
            "url": r[4],
            "updated_at": r[5].isoformat(),
            "chunks": r[6],
            "chunk_count": sum(r[6].values()),
        }
        for r in rows
    ]


@router.delete("/documents/{doc_id:path}")
def delete_document(
    doc_id: str,
    db_url: str = Depends(database_url_dep),  # noqa: B008
) -> dict[str, bool]:
    if not _delete(doc_id, database_url=db_url):
        raise HTTPException(404, "document not found")
    return {"deleted": True}

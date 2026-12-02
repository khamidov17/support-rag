from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()


class AskRequest(BaseModel):
    question: str
    strategy: str | None = None
    rerank: bool | None = None


def _todo():
    raise HTTPException(status_code=501, detail="not implemented")


@router.post("/documents")
def upload_document():  # multipart file (.md/.pdf/.json) or JSON {url} -> {document_id, job_id}
    _todo()


@router.get("/documents")
def list_documents():
    _todo()


@router.delete("/documents/{doc_id:path}")
def delete_document(doc_id: str):
    _todo()


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    _todo()


@router.post("/ask")
def ask(req: AskRequest):
    _todo()


@router.get("/ask/stream")
def ask_stream(question: str, strategy: str | None = None, rerank: bool | None = None):
    # SSE via sse-starlette: events sources, token, citations, done | abstain
    _todo()

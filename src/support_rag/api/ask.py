from __future__ import annotations

import json
import logging
import os
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool

from ..answer.generate import answer, stream_answer
from ..answer.prompts import ABSTAIN_MESSAGE

log = logging.getLogger(__name__)
router = APIRouter()

_hits: dict[str, deque[float]] = defaultdict(deque)


def _limits() -> tuple[int, int]:
    return (
        int(os.environ.get("ASK_MAX_QUESTION_CHARS", "500")),
        int(os.environ.get("ASK_RATE_LIMIT_PER_MIN", "20")),
    )


def reset_rate_limit() -> None:
    _hits.clear()


def _check(request: Request, question: str) -> None:
    """Question length limit + simple in-memory per-IP sliding-window rate limit."""
    max_chars, per_min = _limits()
    if not question.strip():
        raise HTTPException(422, "question is empty")
    if len(question) > max_chars:
        raise HTTPException(422, f"question too long (max {max_chars} characters)")
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_min:
        raise HTTPException(429, "rate limit exceeded, try again in a minute")
    q.append(now)


class AskRequest(BaseModel):
    question: str
    strategy: str | None = None
    rerank: bool | None = None


@router.post("/ask")
async def ask(req: AskRequest, request: Request) -> dict:
    _check(request, req.question)
    try:
        a = await run_in_threadpool(answer, req.question, req.strategy, req.rerank)
    except Exception as e:
        log.exception("ask failed")
        raise HTTPException(502, "answer generation failed") from e
    return a.to_dict()


@router.get("/ask/stream")
async def ask_stream(
    request: Request, question: str, strategy: str | None = None, rerank: bool | None = None
) -> EventSourceResponse:
    _check(request, question)

    async def events():
        try:
            async for ev in iterate_in_threadpool(stream_answer(question, strategy, rerank)):
                yield {"event": ev.event, "data": json.dumps(ev.data)}
        except Exception:
            log.exception("stream failed")
            payload = {"message": ABSTAIN_MESSAGE, "handoff": True, "reason": "error"}
            yield {"event": "abstain", "data": json.dumps(payload)}

    return EventSourceResponse(events())

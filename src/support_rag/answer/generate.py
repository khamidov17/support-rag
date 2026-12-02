from __future__ import annotations

from collections.abc import Iterator

from ..llm.base import LLM
from ..types import Answer, StreamEvent


def answer(
    query: str,
    strategy: str | None = None,
    rerank: bool | None = None,
    llm: LLM | None = None,
) -> Answer:
    """Retrieve -> (abstain if top rerank score < ABSTAIN_THRESHOLD) -> LLM -> parse citations
    -> validate/guard -> log to `queries` (latency per stage, tokens, cost)."""
    raise NotImplementedError


def stream_answer(
    query: str,
    strategy: str | None = None,
    rerank: bool | None = None,
    llm: LLM | None = None,
) -> Iterator[StreamEvent]:
    """Yields StreamEvent: sources, token*, citations, done  (or abstain)."""
    raise NotImplementedError

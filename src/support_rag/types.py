"""Shared dataclasses used across ingestion, retrieval, answering and evals."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


@dataclass
class Document:
    id: str  # stable doc id, e.g. "billing/change-plan" or "ticket/T-1042"
    source_type: str  # "article" | "ticket" | "pdf" | "url" | "markdown"
    title: str
    content: str
    category: str = ""
    url: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    content_hash: str = ""


@dataclass
class Chunk:
    document_id: str
    strategy: str  # "fixed" | "recursive" | "semantic"
    ordinal: int
    text: str
    heading_path: str = ""
    char_start: int = 0
    char_end: int = 0
    token_count: int = 0
    id: int | None = None  # chunks.id once stored
    embedding: list[float] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)  # e.g. injection_risk


@dataclass
class Hit:
    chunk_id: int
    document_id: str
    title: str
    heading_path: str
    text: str
    score: float
    keyword_rank: int | None = None
    vector_rank: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Citation:
    n: int  # number of the source as shown to the model ([1], [2], ...)
    document_id: str
    chunk_id: int
    quote: str = ""


@dataclass
class Answer:
    answer: str
    citations: list[Citation] = field(default_factory=list)
    abstained: bool = False
    handoff: bool = False
    sources: list[Hit] = field(default_factory=list)
    latency_ms: dict[str, float] = field(default_factory=dict)  # retrieve/rerank/generate/total
    tokens: dict[str, int] = field(default_factory=dict)  # input/output
    cost_usd: float = 0.0
    query_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


StreamEventType = Literal["sources", "token", "citations", "done", "abstain"]


@dataclass
class StreamEvent:
    """One SSE event. `event` is the SSE event name, `data` its JSON-serialisable payload."""

    event: StreamEventType
    data: Any = None

"""Answer pipeline.

Output-check policy: if `check_output` flags the answer (foreign URL/email/phone, compliance
phrase, prompt leak) we ABSTAIN and hand off to a human rather than regenerate. It is
deterministic, costs no extra LLM call, and works identically for streaming (where tokens have
already been sent, so the final `abstain` event tells the UI to retract them).
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Iterator
from typing import Any

from psycopg.types.json import Jsonb

from ..config import get_settings
from ..db import get_pool
from ..embeddings import Embedder
from ..llm import get_llm
from ..llm.base import LLM, StreamUsage
from ..retrieval.search import search_with_timings
from ..types import Answer, Citation, Hit, StreamEvent
from .guard import check_output, scan_injection, validate_citations
from .prompts import (
    ABSTAIN_MESSAGE,
    SYSTEM_PROMPT,
    StreamFilter,
    build_messages,
    parse_response,
)

log = logging.getLogger(__name__)
MAX_TOKENS = 700
_CITE = re.compile(r"\[(\d+)\]")


def flagged_chunk_ids(hits: list[Hit]) -> set[int]:
    """Chunks flagged at ingestion (metadata.injection_risk) or by a query-time re-scan."""
    flagged = {h.chunk_id for h in hits if scan_injection(h.text)}
    if hits:
        try:
            with get_pool().connection() as conn:
                rows = conn.execute(
                    "SELECT id FROM chunks WHERE id = ANY(%s) "
                    "AND jsonb_array_length(coalesce(metadata->'injection_risk', '[]'::jsonb)) > 0",
                    ([h.chunk_id for h in hits],),
                ).fetchall()
            flagged |= {r[0] for r in rows}
        except Exception:
            log.exception("could not read chunk metadata")
    return flagged


def _finalize(
    raw: str, hits: list[Hit], flagged: set[int]
) -> tuple[str, list[Citation], str | None]:
    """Parse + validate model output. Returns (text, citations, abstain_reason or None)."""
    text, quotes, insufficient = parse_response(raw)
    if insufficient:
        return "", [], "insufficient_context"
    cited = sorted({int(n) for n in _CITE.findall(text)} | set(quotes))
    cands = [Citation(n=n, document_id="", chunk_id=0, quote=quotes.get(n, "")) for n in cited]
    kept, dropped = validate_citations(text, cands, hits)
    for d in dropped:
        log.info("citation dropped %s", d)
    keep_n = {c.n for c in kept}
    text = _CITE.sub(lambda m: m.group(0) if int(m.group(1)) in keep_n else "", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", text)).strip()
    if not kept:
        return "", [], "no_valid_citations"
    violations = check_output(text, hits, flagged)
    if violations:
        log.warning("output blocked: %s", violations)
        return "", [], "output_check:" + "; ".join(violations)[:300]
    return text, kept, None


def _log_query(a: Answer, question: str, strategy: str, rerank: bool) -> None:
    try:
        with get_pool().connection() as conn:
            conn.execute(
                "INSERT INTO queries (id, question, strategy, rerank, answer, abstained, "
                "citations, latency_ms, tokens, cost_usd) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    a.query_id,
                    question,
                    strategy,
                    rerank,
                    a.answer,
                    a.abstained,
                    Jsonb([c.__dict__ for c in a.citations]),
                    Jsonb(a.latency_ms),
                    Jsonb(a.tokens),
                    a.cost_usd,
                ),
            )
    except Exception:
        log.exception("failed to log query")


class _Run:
    """Shared state for answer() / stream_answer()."""

    def __init__(self, query, strategy, rerank, llm, embedder):
        s = get_settings()
        self.query = query
        self.strategy = strategy or s.chunk_strategy
        self.rerank = s.rerank if rerank is None else rerank
        self.llm = llm
        self.embedder = embedder
        self.t0 = time.perf_counter()
        self.query_id = str(uuid.uuid4())
        self.reason: str | None = None
        self.hits, tm = search_with_timings(
            query, self.strategy, s.top_k, self.rerank, s.candidates, embedder
        )
        self.lat = {
            "retrieve": tm["keyword_ms"] + tm["vector_ms"],
            "rerank": tm["rerank_ms"],
            "generate": 0.0,
        }
        self.top_vector: float = tm.get("top_vector", 1.0)
        self.tokens = {"input": 0, "output": 0}
        self.cost = 0.0
        self.flagged: set[int] = set()

    def early_abstain(self) -> str | None:
        if not self.hits:
            return "no_results"
        if self.rerank and self.hits[0].score < get_settings().abstain_threshold:
            return "low_score"
        if not self.rerank and self.top_vector < get_settings().min_vector_similarity:
            return "low_score"
        return None

    def get_llm(self) -> LLM:
        if self.llm is None:
            self.llm = get_llm()
        return self.llm

    def add_usage(self, pin: int, pout: int, model: str, gen_ms: float) -> None:
        self.tokens = {"input": pin, "output": pout}
        self.cost = get_settings().cost_usd(model, pin, pout)
        self.lat["generate"] = gen_ms

    def finish(self, text: str, cites: list[Citation], reason: str | None) -> Answer:
        self.lat["total"] = (time.perf_counter() - self.t0) * 1000
        self.lat = {k: round(v, 1) for k, v in self.lat.items()}
        self.reason = reason
        abstained = reason is not None
        a = Answer(
            answer=ABSTAIN_MESSAGE if abstained else text,
            citations=[] if abstained else cites,
            abstained=abstained,
            handoff=abstained,
            sources=[] if abstained and reason == "low_score" else self.hits,
            latency_ms=self.lat,
            tokens=self.tokens,
            cost_usd=self.cost,
            query_id=self.query_id,
        )
        _log_query(a, self.query, self.strategy, self.rerank)
        return a

    def messages(self):
        return build_messages(self.query, self.hits, self.flagged)


def answer_with_meta(
    query: str,
    strategy: str | None = None,
    rerank: bool | None = None,
    llm: LLM | None = None,
    embedder: Embedder | None = None,
) -> tuple[Answer, dict[str, Any]]:
    """Like `answer`, plus {"abstain_reason": str | None} for evals."""
    run = _Run(query, strategy, rerank, llm, embedder)
    early = run.early_abstain()
    if early:
        return run.finish("", [], early), {"abstain_reason": early}
    run.flagged = flagged_chunk_ids(run.hits)
    r = run.get_llm().complete(SYSTEM_PROMPT, run.messages(), max_tokens=MAX_TOKENS)
    run.add_usage(r.input_tokens, r.output_tokens, r.model or run.llm.model, r.latency_ms)
    text, cites, reason = _finalize(r.text, run.hits, run.flagged)
    a = run.finish(text, cites, reason)
    return a, {"abstain_reason": reason}


def answer(
    query: str,
    strategy: str | None = None,
    rerank: bool | None = None,
    llm: LLM | None = None,
    embedder: Embedder | None = None,
) -> Answer:
    """Retrieve -> (abstain if top rerank score < ABSTAIN_THRESHOLD) -> LLM -> parse citations
    -> validate/guard -> log to `queries` (latency per stage, tokens, cost)."""
    return answer_with_meta(query, strategy, rerank, llm, embedder)[0]


def _abstain_event(a: Answer, reason: str | None) -> StreamEvent:
    return StreamEvent(
        "abstain",
        {
            "message": a.answer,
            "handoff": True,
            "reason": (reason or "").split(":")[0],
            "latency_ms": a.latency_ms,
            "query_id": a.query_id,
        },
    )


def stream_answer(
    query: str,
    strategy: str | None = None,
    rerank: bool | None = None,
    llm: LLM | None = None,
    embedder: Embedder | None = None,
) -> Iterator[StreamEvent]:
    """Yields StreamEvent: sources, token*, citations, done  (or abstain).

    A threshold abstain emits only `abstain`. A sentinel/guard abstain emits sources (and any
    tokens already sent) and then `abstain`; on `abstain` after tokens the client must discard
    the streamed text. `done` carries the final cleaned `answer` text (dropped citation markers
    removed), latency, tokens and cost.
    """
    run = _Run(query, strategy, rerank, llm, embedder)
    early = run.early_abstain()
    if early:
        yield _abstain_event(run.finish("", [], early), early)
        return
    run.flagged = flagged_chunk_ids(run.hits)
    yield StreamEvent("sources", [{**h.to_dict(), "n": i} for i, h in enumerate(run.hits, 1)])
    flt = StreamFilter()
    usage = StreamUsage()
    for item in run.get_llm().stream(SYSTEM_PROMPT, run.messages(), max_tokens=MAX_TOKENS):
        if isinstance(item, StreamUsage):
            usage = item
            continue
        out = flt.feed(item)
        if out:
            yield StreamEvent("token", out)
    run.add_usage(
        usage.input_tokens,
        usage.output_tokens,
        usage.model or run.llm.model,
        usage.latency_ms or (time.perf_counter() - run.t0) * 1000,
    )
    text, cites, reason = _finalize(flt.full, run.hits, run.flagged)
    a = run.finish(text, cites, reason)
    if reason:
        yield _abstain_event(a, reason)
        return
    yield StreamEvent("citations", [c.__dict__ for c in a.citations])
    yield StreamEvent(
        "done",
        {
            "answer": a.answer,
            "latency_ms": a.latency_ms,
            "tokens": a.tokens,
            "cost_usd": a.cost_usd,
            "query_id": a.query_id,
        },
    )

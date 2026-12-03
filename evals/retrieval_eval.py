"""Retrieval evaluation: document-level qrels, ranx metrics, evidence hit@5. No LLM."""

from __future__ import annotations

import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass

from rapidfuzz import fuzz

from .common import latency_stats, mean, norm_ws
from .dataset import Question

warnings.filterwarnings("ignore", category=SyntaxWarning)

K = 10
METRICS = ["recall@5", "recall@10", "mrr@10", "ndcg@10"]
STRATEGIES = ("fixed", "recursive", "semantic")
FUZZY_THRESHOLD = 90


@dataclass(frozen=True)
class Config:
    strategy: str
    rerank: bool

    @property
    def name(self) -> str:
        return f"{self.strategy}+{'rerank' if self.rerank else 'norerank'}"


def all_configs(strategies=STRATEGIES, rerank: str = "both") -> list[Config]:
    modes = {"on": [True], "off": [False], "both": [False, True]}[rerank]
    return [Config(s, r) for s in strategies for r in modes]


def default_search_fn() -> Callable:
    """Return f(query, strategy, k, rerank) -> (hits, timings dict)."""
    from support_rag.retrieval import search as mod

    fn = getattr(mod, "search_with_timings", None)
    if fn is None:

        def wrap(query, strategy, k, rerank):
            return mod.search(query, strategy=strategy, k=k, rerank=rerank), {}

        return wrap

    def wrap2(query, strategy, k, rerank):
        res = fn(query, strategy=strategy, k=k, rerank=rerank)
        if isinstance(res, tuple) and len(res) == 2:
            return res
        return res, {}

    return wrap2


def evidence_hit(evidence: list[str], texts: list[str]) -> bool:
    """Any evidence sentence inside any text (whitespace-normalised; fuzzy partial >= 90)."""
    ntexts = [norm_ws(t) for t in texts]
    for ev in evidence:
        e = norm_ws(ev)
        if not e:
            continue
        for t in ntexts:
            if e in t or fuzz.partial_ratio(e, t) >= FUZZY_THRESHOLD:
                return True
    return False


def rank_docs(hits) -> list[str]:
    """Chunk list -> document ranking (first occurrence wins)."""
    seen: list[str] = []
    for h in hits:
        if h.document_id not in seen:
            seen.append(h.document_id)
    return seen


def compute_metrics(qrels: dict[str, list[str]], runs: dict[str, list[str]]) -> dict[str, float]:
    """ranx metrics over query ids in qrels. runs: qid -> ranked doc ids (best first)."""
    from ranx import Qrels, Run, evaluate

    if not qrels:
        return {m: 0.0 for m in METRICS}
    q = Qrels.from_dict({qid: {d: 1 for d in docs} for qid, docs in qrels.items()})
    r = {}
    for qid in qrels:
        ranked = runs.get(qid) or ["__none__"]
        n = len(ranked)
        r[qid] = {d: float(n - i) for i, d in enumerate(ranked)}
    res = evaluate(q, Run.from_dict(r), METRICS, make_comparable=True)
    return {m: round(float(res[m]), 4) for m in METRICS}


def run_config(
    questions: list[Question], config: Config, search_fn: Callable | None = None
) -> list[dict]:
    """One record per answerable question."""
    search_fn = search_fn or default_search_fn()
    recs = []
    answerable = [q for q in questions if q.answerable]
    started = time.perf_counter()
    for i, q in enumerate(answerable, 1):
        if i == 1 or i % 25 == 0 or i == len(answerable):
            print(
                f"  [{config.name}] {i}/{len(answerable)} ({time.perf_counter() - started:.0f}s)",
                flush=True,
            )
        t0 = time.perf_counter()
        hits, timings = search_fn(q.question, config.strategy, K, config.rerank)
        lat = (time.perf_counter() - t0) * 1000
        hits = list(hits)[:K]
        recs.append(
            {
                "stage": "retrieval",
                "config": config.name,
                "id": q.id,
                "type": q.type,
                "gold": q.source_ids,
                "ranked_docs": rank_docs(hits),
                "top_chunks": [
                    {"document_id": h.document_id, "chunk_id": h.chunk_id, "score": h.score}
                    for h in hits
                ],
                "evidence_hit@5": evidence_hit(q.evidence, [h.text for h in hits[:5]]),
                "latency_ms": round(lat, 2),
                "timings": timings,
            }
        )
    return recs


def summarize(recs: list[dict]) -> dict:
    def block(rs: list[dict]) -> dict:
        qrels = {r["id"]: r["gold"] for r in rs}
        runs = {r["id"]: r["ranked_docs"] for r in rs}
        m = compute_metrics(qrels, runs)
        m["evidence_hit@5"] = round(mean([1.0 if r["evidence_hit@5"] else 0.0 for r in rs]), 4)
        m["n"] = len(rs)
        return m

    out = {"overall": block(recs), "by_type": {}}
    for t in sorted({r["type"] for r in recs}):
        out["by_type"][t] = block([r for r in recs if r["type"] == t])
    out["latency_ms"] = latency_stats([r["latency_ms"] for r in recs])
    return out


def best_config(summaries: dict[str, dict]) -> str:
    return max(summaries, key=lambda c: (summaries[c]["overall"]["ndcg@10"], c))

from rag_fixtures import *  # noqa: F403
from rag_fixtures import WordOverlapReranker  # noqa: F401
from support_rag.retrieval.fusion import rrf
from support_rag.retrieval.keyword import search_keyword
from support_rag.retrieval.rerank import rerank
from support_rag.retrieval.search import search, search_with_timings
from support_rag.retrieval.vector import search_vector
from support_rag.types import Hit


def H(cid, kr=None, vr=None, score=0.0, text="t"):
    return Hit(cid, f"d{cid}", "T", "H", text, score, kr, vr)


def test_rrf_math_dedupe_and_ranks():
    kw = [H(1, kr=1), H(2, kr=2), H(3, kr=3)]
    vec = [H(2, vr=1), H(4, vr=2), H(1, vr=3)]
    out = rrf([kw, vec], k=60)
    assert [h.chunk_id for h in out] == [2, 1, 4, 3]
    by = {h.chunk_id: h for h in out}
    assert by[2].score == 1 / 62 + 1 / 61
    assert by[1].score == 1 / 61 + 1 / 63
    assert (by[2].keyword_rank, by[2].vector_rank) == (2, 1)
    assert (by[3].keyword_rank, by[3].vector_rank) == (3, None)
    assert len(out) == 4
    assert len(rrf([kw, vec], limit=2)) == 2
    assert kw[0].score == 0.0  # inputs not mutated


def test_keyword_strict_and_filtered_by_strategy(seeded):
    hits = search_keyword("reset password", "fixed")
    assert hits[0].document_id == "account/reset-password"
    assert hits[0].keyword_rank == 1 and hits[0].title == "Reset your password"
    assert search_keyword("reset password", "recursive") == []


def test_keyword_or_fallback(seeded):
    # strict AND fails (no chunk has both), OR fallback finds each term
    hits = search_keyword("downgrade rate limits", "fixed")
    assert {h.document_id for h in hits} >= {"billing/change-plan", "api/rate-limits"}


def test_keyword_empty(seeded):
    assert search_keyword("   ", "fixed") == []
    assert search_keyword("zzzzqqq", "fixed") == []


def test_vector(seeded, fake_emb):
    hits = search_vector("how do I upgrade my subscription plan", "fixed", embedder=fake_emb)
    assert hits[0].document_id == "billing/change-plan"
    assert [h.vector_rank for h in hits] == list(range(1, len(hits) + 1))
    assert hits[0].score > hits[-1].score
    assert search_vector("x", "semantic", embedder=fake_emb) == []


def test_hybrid_search_no_rerank_and_timings(seeded, fake_emb):
    hits, t = search_with_timings("reset password", "fixed", k=3, rerank=False, embedder=fake_emb)
    assert hits[0].document_id == "account/reset-password"
    assert len(hits) <= 3
    assert hits[0].keyword_rank and hits[0].vector_rank
    assert (
        set(t) == {"keyword_ms", "vector_ms", "rerank_ms", "top_vector"} and t["rerank_ms"] == 0.0
    )


def test_hybrid_search_with_rerank(seeded, fake_emb, mock_rerank):
    hits, t = search_with_timings("rate limit per minute", "fixed", k=2, embedder=fake_emb)
    assert hits[0].document_id == "api/rate-limits"
    assert hits[0].score >= hits[1].score and len(hits) == 2
    assert t["rerank_ms"] >= 0
    assert search("rate limit", "fixed", embedder=fake_emb)


def test_rerank_reorders_with_mock(monkeypatch):
    from support_rag.retrieval import rerank as mod

    class M:
        def rerank(self, q, docs, **kw):
            return [0.1, 5.0, 2.0]

    monkeypatch.setattr(mod, "_get_model", lambda n, t=None: M())
    hits = [H(1, text="a"), H(2, text="b"), H(3, text="c")]
    out = rerank("q", hits, k=2)
    assert [h.chunk_id for h in out] == [2, 3]
    assert out[0].score == 5.0
    assert hits[0].score == 0.0
    assert rerank("q", [], k=2) == []

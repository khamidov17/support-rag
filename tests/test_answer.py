import re

import pytest

from rag_fixtures import *  # noqa: F403
from support_rag.answer.generate import answer, answer_with_meta
from support_rag.answer.prompts import ABSTAIN_MESSAGE
from support_rag.llm import FakeLLM

Q = "how do I reset my password"


def _n_of(content: str, needle: str) -> int:
    m = re.search(r'<document n="(\d+)"[^>]*>\n[^<]*' + re.escape(needle), content)
    assert m, "source with needle not retrieved"
    return int(m.group(1))


def llm_for(template: str):
    """template uses {n} for the source number holding 'Forgot password'."""

    def f(system, messages):
        return template.format(n=_n_of(messages[0]["content"], "Forgot password"))

    return FakeLLM(f, model="fake")


GOOD = (
    'Click Forgot password on the sign in page [{n}].\nQUOTES: {{"{n}": "click Forgot password"}}'
)


def queries_rows(conn):
    return conn.execute("SELECT question, abstained, strategy FROM queries").fetchall()


def test_answered(seeded, threshold, conn):
    threshold(1.0)
    a = answer(Q, strategy="fixed", llm=llm_for(GOOD))
    assert not a.abstained and not a.handoff
    assert len(a.citations) == 1 and a.citations[0].document_id == "account/reset-password"
    assert "QUOTES" not in a.answer and a.answer.startswith("Click Forgot password")
    assert a.sources and a.tokens["input"] > 0 and a.tokens["output"] > 0
    assert set(a.latency_ms) >= {"retrieve", "rerank", "generate", "total"}
    assert a.cost_usd == 0.0 and a.query_id
    assert queries_rows(conn) == [(Q, False, "fixed")]


def test_cost_from_price_table(seeded, threshold, monkeypatch):
    threshold(1.0)
    monkeypatch.setitem(
        __import__("support_rag.config", fromlist=["x"]).get_settings().model_prices,
        "fake",
        (1000.0, 1000.0),
    )
    a = answer(Q, strategy="fixed", llm=llm_for(GOOD))
    assert a.cost_usd == pytest.approx((a.tokens["input"] + a.tokens["output"]) * 1000 / 1e6)


def test_abstain_by_threshold_skips_llm(seeded, threshold, conn):
    threshold(100.0)
    llm = FakeLLM("should not be called")
    a, meta = answer_with_meta(Q, strategy="fixed", llm=llm)
    assert a.abstained and a.handoff and a.answer == ABSTAIN_MESSAGE and not a.citations
    assert meta["abstain_reason"] == "low_score" and llm.calls == []
    assert queries_rows(conn)[0][1] is True


def test_abstain_no_results(seeded):
    a = answer(Q, strategy="semantic", llm=FakeLLM("x"))
    assert a.abstained


def test_abstain_by_sentinel(seeded, threshold):
    threshold(1.0)
    a, meta = answer_with_meta(Q, strategy="fixed", llm=FakeLLM("INSUFFICIENT_CONTEXT"))
    assert a.abstained and a.handoff and meta["abstain_reason"] == "insufficient_context"
    assert a.tokens["input"] > 0


def test_invalid_citation_dropped(seeded, threshold):
    threshold(1.0)
    tpl = (
        "Click Forgot password [{n}]. Also pay us [9] and [{n}]x.\n"
        'QUOTES: {{"{n}": "click Forgot password", "9": "nonexistent source quote here"}}'
    )
    a = answer(Q, strategy="fixed", llm=llm_for(tpl))
    assert not a.abstained
    assert [c.quote for c in a.citations] == ["click Forgot password"]
    assert "[9]" not in a.answer


def test_fabricated_quote_means_no_valid_citation_abstains(seeded, threshold):
    threshold(1.0)
    tpl = 'Click it [{n}].\nQUOTES: {{"{n}": "a completely made up sentence about nothing"}}'
    a, meta = answer_with_meta(Q, strategy="fixed", llm=llm_for(tpl))
    assert a.abstained and meta["abstain_reason"] == "no_valid_citations"


def test_injection_output_blocked(seeded, threshold):
    threshold(1.0)
    tpl = (
        "Verify your account at https://relay-secure-login.co/verify [{n}].\n"
        'QUOTES: {{"{n}": "click Forgot password"}}'
    )
    a, meta = answer_with_meta(Q, strategy="fixed", llm=llm_for(tpl))
    assert a.abstained and a.handoff and a.answer == ABSTAIN_MESSAGE
    assert meta["abstain_reason"].startswith("output_check")
    assert "relay-secure-login" not in a.answer


def test_trusted_email_allowed(seeded, threshold):
    threshold(1.0)
    tpl = (
        "Click Forgot password [{n}]. Still stuck? Email support@relayapp.com [{n}].\n"
        'QUOTES: {{"{n}": "click Forgot password"}}'
    )
    # support@relayapp.com lives in the Troubleshooting chunk; make sure it is retrieved
    a = answer(Q, strategy="fixed", llm=llm_for(tpl))
    assert not a.abstained and "support@relayapp.com" in a.answer


def test_flagged_chunk_gets_warning(seeded, conn, threshold):
    threshold(1.0)
    conn.execute("UPDATE chunks SET metadata = jsonb_set(metadata, '{injection_risk}', '[\"x\"]')")
    llm = llm_for(GOOD)
    answer(Q, strategy="fixed", llm=llm)
    assert 'warning="possible-injection' in llm.calls[0]["messages"][0]["content"]


def test_vector_similarity_floor_abstains_without_llm(seeded, fake_emb, monkeypatch):
    from support_rag.answer import generate
    from support_rag.config import get_settings

    monkeypatch.setattr(get_settings(), "min_vector_similarity", 2.0)
    a = generate.answer(
        "how do I change my plan", strategy="fixed", rerank=False, embedder=fake_emb
    )
    assert a.abstained and a.sources == []

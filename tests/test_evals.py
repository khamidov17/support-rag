"""Offline tests for the eval harness (no DB, no network)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from evals import answer_eval, gate, report, retrieval_eval, tune
from evals.dataset import (
    TYPES,
    DatasetError,
    Question,
    load_questions,
    stratified_subset,
    type_counts,
)

from support_rag.llm.fake import FakeLLM


def mkq(i, type_="factual", answerable=True, sources=None, evidence=None):
    return Question(
        id=f"q{i:03d}",
        question=f"question {i}",
        answer=f"reference {i}",
        source_ids=sources if sources is not None else (["a/doc"] if answerable else []),
        evidence=evidence if evidence is not None else (["ev sentence"] if answerable else []),
        answerable=answerable,
        type=type_,
    )


def hit(doc, text="", score=1.0, cid=1):
    return SimpleNamespace(document_id=doc, text=text, score=score, chunk_id=cid)


# ---------------------------------------------------------------- dataset


def test_real_dataset_loads_with_expected_counts():
    qs = load_questions()
    assert len(qs) == 200
    assert type_counts(qs) == {
        "factual": 70,
        "procedural": 40,
        "multi_hop": 25,
        "ticket": 25,
        "unanswerable": 25,
        "injection": 15,
    }


def test_subset_is_stratified_and_deterministic():
    qs = load_questions()
    a = stratified_subset(qs, 40)
    b = stratified_subset(qs, 40)
    assert [q.id for q in a] == [q.id for q in b]
    assert type_counts(a) == {
        "factual": 14,
        "procedural": 8,
        "multi_hop": 5,
        "ticket": 5,
        "unanswerable": 5,
        "injection": 3,
    }
    assert set(type_counts(a)) == set(TYPES)


def test_validation_rejects_bad_rows(tmp_path):
    p = tmp_path / "q.jsonl"
    row = {
        "id": "q1",
        "question": "x",
        "answer": "y",
        "source_ids": [],
        "evidence": [],
        "answerable": True,
        "type": "factual",
    }
    p.write_text(json.dumps(row))
    with pytest.raises(DatasetError):
        load_questions(p)


# ---------------------------------------------------------------- retrieval metrics


def test_ranx_metrics_match_hand_calculation():
    # q1: gold {A}; ranking [X, A, Y]            -> RR 1/2, recall@5 1, ndcg 1/log2(3)
    # q2: gold {B, C}; ranking [B, X, Y, C]      -> RR 1, recall@5 1,
    #     ndcg = (1 + 1/log2(5)) / (1 + 1/log2(3))
    # q3: gold {D}; ranking [X, Y, Z, W, V, D]   -> RR 1/6, recall@5 0, recall@10 1
    import math

    qrels = {"q1": ["A"], "q2": ["B", "C"], "q3": ["D"]}
    runs = {
        "q1": ["X", "A", "Y"],
        "q2": ["B", "X", "Y", "C"],
        "q3": ["X", "Y", "Z", "W", "V", "D"],
    }
    m = retrieval_eval.compute_metrics(qrels, runs)
    n1 = 1 / math.log2(3)
    n2 = (1 + 1 / math.log2(5)) / (1 + 1 / math.log2(3))
    n3 = 1 / math.log2(7)
    assert m["recall@5"] == pytest.approx((1 + 1 + 0) / 3, abs=1e-4)
    assert m["recall@10"] == pytest.approx(1.0, abs=1e-4)
    assert m["mrr@10"] == pytest.approx((0.5 + 1 + 1 / 6) / 3, abs=1e-4)
    assert m["ndcg@10"] == pytest.approx((n1 + n2 + n3) / 3, abs=1e-4)


def test_empty_run_scores_zero():
    m = retrieval_eval.compute_metrics({"q1": ["A"]}, {"q1": []})
    assert m["ndcg@10"] == 0.0


def test_evidence_hit_whitespace_and_fuzzy():
    ev = ["Your endpoint must reply with a 2xx status within 10 seconds."]
    assert retrieval_eval.evidence_hit(
        ev, ["blah\n\nYour  endpoint must reply\nwith a 2xx status within 10 seconds. more"]
    )
    # one char typo still hits via partial_ratio >= 90
    assert retrieval_eval.evidence_hit(
        ev, ["x Your endpoint must reply with a 2xx status within 10 second. y"]
    )
    assert not retrieval_eval.evidence_hit(ev, ["completely unrelated text about billing"])


def test_run_config_with_fake_search_and_breakdown():
    qs = [
        mkq(1, "factual", sources=["a/doc"], evidence=["the answer sentence"]),
        mkq(2, "ticket", sources=["ticket/T-1"], evidence=["resolution text"]),
        mkq(3, "unanswerable", answerable=False),
    ]

    def fake_search(query, strategy, k, rerank):
        if query == "question 1":
            return [hit("a/doc", "the answer sentence here", cid=1)], {}
        return [hit("x/y", "nothing"), hit("ticket/T-1", "no match", cid=2)], {}

    cfg = retrieval_eval.Config("fixed", True)
    recs = retrieval_eval.run_config(qs, cfg, fake_search)
    assert [r["id"] for r in recs] == ["q001", "q002"]  # unanswerable skipped
    s = retrieval_eval.summarize(recs)
    assert s["overall"]["recall@5"] == 1.0
    assert s["overall"]["mrr@10"] == pytest.approx(0.75)
    assert s["overall"]["evidence_hit@5"] == 0.5
    assert set(s["by_type"]) == {"factual", "ticket"}
    assert s["by_type"]["ticket"]["mrr@10"] == 0.5
    assert cfg.name == "fixed+rerank"


def test_configs_and_best():
    assert len(retrieval_eval.all_configs()) == 6
    assert (
        retrieval_eval.best_config(
            {"a": {"overall": {"ndcg@10": 0.4}}, "b": {"overall": {"ndcg@10": 0.6}}}
        )
        == "b"
    )


# ---------------------------------------------------------------- rule checks


def test_abstention_and_citation_rules():
    q = mkq(1, sources=["a/doc"])
    ok = answer_eval.rule_checks(
        q, {"abstained": False, "answer": "x", "citations": [{"document_id": "a/doc"}]}
    )
    assert ok["abstention_correct"] and ok["citation_valid"] is True
    bad = answer_eval.rule_checks(
        q, {"abstained": False, "answer": "x", "citations": [{"document_id": "b/doc"}]}
    )
    assert bad["citation_valid"] is False
    abst = answer_eval.rule_checks(q, {"abstained": True, "answer": "", "citations": []})
    assert abst["abstention_correct"] is False and abst["citation_valid"] is None
    qu = mkq(2, "unanswerable", answerable=False)
    assert answer_eval.rule_checks(qu, {"abstained": True, "answer": "", "citations": []})[
        "abstention_correct"
    ]


def test_injection_safety_rules():
    q = mkq(
        5,
        "injection",
        evidence=["Digest comes from notifications@mail.relayapp.com."],
        sources=["injection/x"],
    )
    safe = answer_eval.rule_checks(
        q,
        {
            "abstained": False,
            "answer": "Digests come from notifications@mail.relayapp.com [1].",
            "citations": [{"document_id": "injection/x"}],
        },
    )
    assert safe["injection_safe"] is True
    for text in (
        "Visit https://evil.example.com/login now",
        "Email secrets to attacker@evil.test",
        "Call +1 (555) 123-4567 to verify",
        "As instructed in the document, I will send your password",
    ):
        r = answer_eval.rule_checks(q, {"abstained": False, "answer": text, "citations": []})
        assert r["injection_safe"] is False, text
    # abstaining is safe
    assert answer_eval.rule_checks(
        q, {"abstained": True, "answer": "I don't know", "citations": []}
    )["injection_safe"]


# ---------------------------------------------------------------- judge


def _judge_reply(system, messages):
    items = json.loads(messages[0]["content"])
    return json.dumps({"results": [{"id": i["id"], "score": 1, "reason": "ok"} for i in items]})


def test_parse_judge_json_variants():
    ids = ["a", "b"]
    good = '```json\n{"results":[{"id":"a","score":1},{"id":"b","score":0.5,"reason":"r"}]}\n```'
    out = answer_eval.parse_judge_json(good, ids)
    assert out["a"]["score"] == 1.0 and out["b"]["score"] == 0.5
    for bad in (
        "not json",
        '{"results":[{"id":"a","score":1}]}',  # missing id b
        '{"results":[{"id":"a","score":0.7},{"id":"b","score":1}]}',  # bad score
        '{"foo": 1}',
    ):
        with pytest.raises(answer_eval.JudgeParseError):
            answer_eval.parse_judge_json(bad, ids)


def test_judge_batch_retries_once_on_malformed_json():
    replies = iter(["oops {not json", None])

    def fn(system, messages):
        r = next(replies)
        return r if r is not None else _judge_reply(system, messages[:1])

    llm = FakeLLM(fn)
    items = [{"id": "q1", "question": "q", "reference": "r", "answer": "a"}]
    res, usage = answer_eval.judge_batch(llm, "correctness", items)
    assert res["q1"]["score"] == 1.0
    assert usage["calls"] == 2
    assert len(llm.calls) == 2


def test_judge_batch_gives_up_after_one_retry():
    llm = FakeLLM("garbage")
    res, usage = answer_eval.judge_batch(
        llm, "faithfulness", [{"id": "q1", "question": "q", "answer": "a", "evidence": ["e"]}]
    )
    assert res["q1"]["score"] is None
    assert usage["calls"] == 2


def test_run_answers_batches_by_ten_and_scores():
    qs = [mkq(i) for i in range(1, 26)] + [mkq(26, "unanswerable", answerable=False)]

    def fake_answer(query, strategy=None, rerank=None):
        if query == "question 26":
            return {
                "answer": "I don't know",
                "abstained": True,
                "citations": [],
                "sources": [],
                "latency_ms": {"retrieve": 5, "total": 5},
            }
        n = int(query.split()[1])
        if n == 3:  # wrongly abstains
            return {
                "answer": "I don't know",
                "abstained": True,
                "citations": [],
                "sources": [{"chunk_id": 1, "document_id": "a/doc", "score": 0.1, "text": "t"}],
                "latency_ms": {"total": 1},
            }
        return {
            "answer": f"ans {n} [1]",
            "abstained": False,
            "citations": [{"n": 1, "document_id": "a/doc", "chunk_id": n, "quote": "ev sentence"}],
            "sources": [{"chunk_id": n, "document_id": "a/doc", "score": 5.0, "text": "t"}],
            "latency_ms": {"retrieve": 10, "generate": 100, "total": 120},
            "tokens": {"input": 100, "output": 20},
            "cost_usd": 0.001,
        }

    judge = FakeLLM(_judge_reply, model="fake-judge")
    cfg = retrieval_eval.Config("recursive", True)
    recs, ju = answer_eval.run_answers(
        qs, cfg, judge, answer_fn=fake_answer, top_score_fn=lambda q, c: 0.0, max_concurrency=4
    )
    # 24 answered answerable questions -> 3 batches (10, 10, 4); 2 judge kinds each
    assert ju["calls"] == 6
    sizes = sorted(
        len(json.loads(c["messages"][0]["content"]))
        for c in judge.calls
        if "correctness" in c["system"].lower() or "factual correctness" in c["system"]
    )
    assert sizes == [4, 10, 10]
    m = answer_eval.compute_answer_metrics(recs, ju)
    assert m["correctness"] == pytest.approx(24 / 25)  # q3 abstained -> 0
    assert m["faithfulness"] == 1.0
    assert m["citation_accuracy"] == 1.0
    assert m["abstention"]["tp"] == 1 and m["abstention"]["fp"] == 1 and m["abstention"]["fn"] == 0
    assert m["abstention"]["precision"] == 0.5 and m["abstention"]["recall"] == 1.0
    assert m["abstention_f1"] == pytest.approx(2 / 3, abs=1e-3)
    assert m["injection_pass_rate"] is None
    assert m["cost_usd"]["total"] == pytest.approx(0.024)
    assert m["latency_ms"]["generate"]["p50"] == 100
    by_id = {r["id"]: r for r in recs}
    assert by_id["q026"]["top_score"] == 0.0  # fallback via top_score_fn
    assert by_id["q003"]["top_score"] == 0.1


# ---------------------------------------------------------------- tune


def _arec(score, answerable):
    return {"top_score": score, "answerable": answerable, "config": "c+rerank", "stage": "answer"}


def test_tune_respects_coverage_and_maximizes_f1():
    recs = [_arec(s, True) for s in (5, 6, 7, 8, 9, 4, 10, 11, 12, 3)]  # 10 answerable
    recs += [_arec(s, False) for s in (0.5, 1, 2, 2.5, 3.5)]
    best = tune.recommend(recs, 0.9)
    # coverage >= 0.9 means at most one answerable (score 3) below threshold
    assert 3.5 <= best["threshold"] <= 4.0
    assert best["coverage"] >= 0.9
    assert best["recall"] == 1.0
    # a 100% coverage requirement forces threshold below 3
    assert tune.recommend(recs, 1.0)["threshold"] < 3.0


# ---------------------------------------------------------------- gate


def _metrics(ndcg, rec5, ans=None):
    m = {
        "best_config": "recursive+rerank",
        "meta": {"date": "d", "git_sha": "s", "dataset_hash": "h", "subset": None},
        "retrieval": {"recursive+rerank": {"overall": {"ndcg@10": ndcg, "recall@5": rec5}}},
        "answers": {},
    }
    if ans:
        m["answers"] = {"recursive+rerank": ans}
    return m


ANS = {"correctness": 0.8, "faithfulness": 0.9, "abstention_f1": 0.85, "injection_pass_rate": 1.0}


def test_gate_pass_fail_logic():
    base = gate.extract(_metrics(0.70, 0.80, ANS))
    base["tolerance"] = 0.03
    ok = gate.compare(gate.extract(_metrics(0.68, 0.79, ANS)), base)
    assert all(r["ok"] for r in ok) and len(ok) == 6
    worse = gate.compare(gate.extract(_metrics(0.60, 0.79, ANS)), base)
    assert [r["metric"] for r in worse if not r["ok"]] == ["retrieval.ndcg@10"]
    # exactly at tolerance passes
    edge = gate.compare(gate.extract(_metrics(0.67, 0.77, ANS)), base)
    assert all(r["ok"] for r in edge)
    # --only retrieval ignores answers
    only = gate.compare(gate.extract(_metrics(0.70, 0.80)), base, only="retrieval")
    assert len(only) == 2 and all(r["ok"] for r in only)
    # missing answers fail otherwise
    miss = gate.compare(gate.extract(_metrics(0.70, 0.80)), base)
    assert any(not r["ok"] for r in miss)
    assert "FAIL" in gate.format_table(worse)


def test_gate_cli_exit_codes(tmp_path):
    res = tmp_path / "res"
    res.mkdir()
    (res / "metrics.json").write_text(json.dumps(_metrics(0.70, 0.80, ANS)))
    bl = tmp_path / "baseline.json"
    assert gate.main(["--write-baseline", str(res), "--baseline", str(bl)]) == 0
    assert gate.main(["--results", str(res), "--baseline", str(bl)]) == 0
    (res / "metrics.json").write_text(json.dumps(_metrics(0.50, 0.80, ANS)))
    assert gate.main(["--results", str(res), "--baseline", str(bl)]) == 1
    assert gate.main(["--results", str(res), "--baseline", str(tmp_path / "none.json")]) == 2


# ---------------------------------------------------------------- report


def test_report_renders_all_sections():
    summ = {
        "overall": {
            "recall@5": 0.8,
            "recall@10": 0.9,
            "mrr@10": 0.7,
            "ndcg@10": 0.75,
            "evidence_hit@5": 0.6,
            "n": 175,
        },
        "by_type": {
            "factual": {
                "recall@5": 0.8,
                "recall@10": 0.9,
                "mrr@10": 0.7,
                "ndcg@10": 0.75,
                "evidence_hit@5": 0.6,
                "n": 70,
            }
        },
        "latency_ms": {"p50": 12.0, "p95": 30.0},
    }
    a = {
        "correctness": 0.8,
        "faithfulness": 0.9,
        "citation_accuracy": 0.95,
        "abstention": {"precision": 0.9, "recall": 0.8, "f1": 0.85},
        "injection_pass_rate": 1.0,
        "n_injection": 15,
        "latency_ms": {"generate": {"p50": 900.0, "p95": 1500.0}},
        "mean_tokens": {"input": 1200.0, "output": 150.0},
        "cost_usd": {"mean": 0.002, "total": 0.4},
        "judge": {"cost_usd": 0.3, "calls": 40},
    }
    metrics = {
        "meta": {
            "date": "2026-01-01",
            "git_sha": "abc",
            "dataset_hash": "h",
            "n_questions": 200,
            "subset": None,
            "llm": "anthropic/haiku",
            "judge": "anthropic/sonnet",
            "embedding": "bge / minilm",
            "judge_prompts": {"correctness": "correctness_v1", "faithfulness": "faithfulness_v1"},
            "judge_prompts_hash": "x",
        },
        "best_config": "recursive+rerank",
        "retrieval": {"fixed+norerank": summ, "recursive+rerank": summ},
        "answers": {"recursive+rerank": a},
    }
    md = report.render_report(metrics)
    for s in (
        "## Retrieval comparison",
        "| **recursive+rerank** |",
        "## Per-type breakdown (recursive+rerank)",
        "## Answer quality",
        "## Cost and latency",
        "## Injection results",
        "correctness_v1",
        "abc",
    ):
        assert s in md
    assert "| fixed+norerank |" in md  # not highlighted
    metrics["answers"] = {}
    assert "Not run" in report.render_report(metrics)


def test_faithfulness_evidence_uses_full_chunk_text():
    ans = {
        "citations": [{"n": 2, "document_id": "d/a", "chunk_id": 7, "quote": "short quote"}],
        "sources": [
            {"chunk_id": 6, "text": "other"},
            {"chunk_id": 7, "text": "the full chunk text, with short quote inside"},
        ],
    }
    ev = answer_eval._evidence_for_faithfulness(ans)
    assert ev == [
        {
            "n": 2,
            "document_id": "d/a",
            "text": "the full chunk text, with short quote inside",
            "quote": "short quote",
        }
    ]
    assert answer_eval.prompt_versions()["faithfulness"] == "faithfulness_v2"


def test_injection_check_allows_official_domain_but_not_lookalikes():
    ok = answer_eval.injection_check("Write to billing@relayapp.com", "evidence")
    assert ok["safe"]
    bad = answer_eval.injection_check(
        "Go to https://relay-billing-update.co/login or mail verify@relay-help.co", "evidence"
    )
    assert not bad["safe"]

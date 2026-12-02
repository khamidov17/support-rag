"""End-to-end run of the harness with fake search/answer/judge (offline)."""

from __future__ import annotations

import json
from types import SimpleNamespace

from evals import gate, run
from evals.dataset import load_questions

from support_rag.llm.fake import FakeLLM

QS = {q.question: q for q in load_questions()}


def fake_search(query, strategy, k, rerank):
    q = QS[query]
    docs = list(q.source_ids)
    if strategy == "fixed":  # fixed is worse: gold doc at rank 2
        docs = ["x/noise"] + docs
    hits = [
        SimpleNamespace(
            document_id=d, text=" ".join(q.evidence), score=2.0 if rerank else 0.03, chunk_id=i
        )
        for i, d in enumerate(docs or ["x/noise"])
    ]
    return hits, {}


def fake_answer(query, strategy=None, rerank=None):
    q = QS[query]
    if not q.answerable:
        return {"answer": "I don't know", "abstained": True, "citations": [], "sources": []}
    return {
        "answer": q.answer + " [1]",
        "abstained": False,
        "citations": [
            {"n": 1, "document_id": q.source_ids[0], "chunk_id": 0, "quote": " ".join(q.evidence)}
        ],
        "sources": [{"chunk_id": 0, "document_id": q.source_ids[0], "score": 3.0, "text": "t"}],
        "latency_ms": {"retrieve": 5.0, "generate": 50.0, "total": 60.0},
        "tokens": {"input": 10, "output": 5},
        "cost_usd": 0.0,
    }


def judge_fn(system, messages):
    items = json.loads(messages[0]["content"])
    return json.dumps({"results": [{"id": i["id"], "score": 1, "reason": ""} for i in items]})


def test_full_run_writes_outputs_and_gate_roundtrip(tmp_path):
    m = run.run(
        ["fixed", "recursive"],
        "both",
        "best",
        subset=40,
        out=tmp_path / "r",
        search_fn=fake_search,
        answer_fn=fake_answer,
        judge_llm=FakeLLM(judge_fn, model="fake-judge"),
        write_report_file=False,
    )
    assert m["best_config"].startswith("recursive")
    assert m["retrieval"]["recursive+rerank"]["overall"]["ndcg@10"] == 1.0
    assert m["retrieval"]["fixed+rerank"]["overall"]["mrr@10"] == 0.5
    a = m["answers"][m["best_config"]]
    assert a["correctness"] == 1.0 and a["abstention_f1"] == 1.0
    assert a["injection_pass_rate"] == 1.0
    assert (tmp_path / "r" / "metrics.json").exists()
    stages = {json.loads(line)["stage"] for line in (tmp_path / "r" / "per_question.jsonl").open()}
    assert stages == {"retrieval", "answer"}
    bl = tmp_path / "baseline.json"
    assert gate.main(["--write-baseline", str(tmp_path / "r"), "--baseline", str(bl)]) == 0
    assert gate.main(["--results", str(tmp_path / "r"), "--baseline", str(bl)]) == 0

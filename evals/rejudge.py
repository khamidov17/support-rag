"""python -m evals.rejudge SRC_DIR OUT_DIR [--only faithfulness] [--limit N]

Re-run only the judge for one metric on answers already stored in SRC_DIR/per_question.jsonl
(no regeneration) and write a new results dir with recomputed metrics."""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import answer_eval

BATCH = 5  # full chunk texts make prompts large; small batches avoid CLI timeouts


def rejudge(src: Path, out: Path, kind: str = "faithfulness", limit: int | None = None) -> dict:
    from support_rag.llm.factory import get_judge_llm

    llm = get_judge_llm()
    metrics = json.loads((src / "metrics.json").read_text())
    recs = [json.loads(line) for line in (src / "per_question.jsonl").read_text().splitlines()]
    targets = [r for r in recs if r["stage"] == "answer" and r["citations"] and not r["error"]]
    targets = targets[:limit] if limit else targets
    usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0, "model": llm.model}
    batches = [targets[i : i + BATCH] for i in range(0, len(targets), BATCH)]

    def run_batch(batch: list[dict]):
        items = [
            {
                "id": r["id"],
                "question": r["question"],
                "answer": r["answer"],
                "evidence": answer_eval._evidence_for_faithfulness(r),
            }
            for r in batch
        ]
        try:
            return answer_eval.judge_batch(llm, kind, items)
        except Exception as e:  # e.g. CLI timeout: leave score None, count as parse failure
            empty = {"input_tokens": 0, "output_tokens": 0, "calls": 0}
            return {
                r["id"]: {"score": None, "reason": f"judge_error: {type(e).__name__}"}
                for r in batch
            }, empty

    with ThreadPoolExecutor(max_workers=6) as pool:
        for batch, (res, u) in zip(batches, pool.map(run_batch, batches), strict=True):
            for k in ("input_tokens", "output_tokens", "calls"):
                usage[k] += u[k]
            for r in batch:
                r["judge"][kind] = res[r["id"]]
    for name, m in metrics["answers"].items():
        arecs = [r for r in recs if r["stage"] == "answer" and r["config"] == name]
        old_judge = m.get("judge")
        new = answer_eval.compute_answer_metrics(arecs, usage)
        if old_judge:  # keep the original correctness-judge cost, add the rejudge cost
            new["judge"] = {
                "calls": old_judge["calls"] + usage["calls"],
                "input_tokens": old_judge["input_tokens"] + usage["input_tokens"],
                "output_tokens": old_judge["output_tokens"] + usage["output_tokens"],
                "model": usage["model"],
                "cost_usd": round(old_judge["cost_usd"] + new["judge"]["cost_usd"], 6),
            }
        metrics["answers"][name] = new
    metrics["meta"]["judge_prompts"] = answer_eval.prompt_versions()
    metrics["meta"]["judge_prompts_hash"] = answer_eval.prompt_hash()
    metrics["meta"]["rejudged_from"] = str(src.name)
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    with (out / "per_question.jsonl").open("w") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return metrics


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.rejudge")
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--only", default="faithfulness", choices=["faithfulness"])
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args(argv)
    m = rejudge(a.src, a.out, a.only, a.limit)
    for name, am in m["answers"].items():
        print(name, "faithfulness", am["faithfulness"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

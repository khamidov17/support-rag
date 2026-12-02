"""python -m evals.run [--strategies ...] [--rerank on|off|both] [--answers none|best|all]
[--subset N] [--out DIR]"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import answer_eval, retrieval_eval
from .common import git_sha
from .dataset import QUESTIONS_PATH, dataset_hash, load_questions, select, type_counts
from .report import write_report

RESULTS_DIR = Path(__file__).resolve().parent / "results"


def build_meta(n_questions: int, subset: int | None) -> dict:
    from support_rag.config import get_settings

    s = get_settings()
    return {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "git_sha": git_sha(),
        "dataset_hash": dataset_hash(QUESTIONS_PATH),
        "n_questions": n_questions,
        "subset": subset,
        "llm": f"{s.llm_provider}/{s.llm_model}",
        "judge": f"{s.judge_provider}/{s.judge_model}",
        "embedding": f"{s.embedding_model} / {s.rerank_model}",
        "judge_prompts": answer_eval.prompt_versions(),
        "judge_prompts_hash": answer_eval.prompt_hash(),
    }


def run(
    strategies: list[str],
    rerank: str = "both",
    answers: str = "none",
    subset: int | None = None,
    out: Path | None = None,
    search_fn=None,
    answer_fn=None,
    judge_llm=None,
    write_report_file: bool = True,
) -> dict:
    questions = select(load_questions(), subset)
    out = out or RESULTS_DIR / datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    search_fn = search_fn or retrieval_eval.default_search_fn()
    per_q: list[dict] = []

    summaries: dict[str, dict] = {}
    for cfg in retrieval_eval.all_configs(strategies, rerank):
        print(f"[retrieval] {cfg.name}", file=sys.stderr)
        recs = retrieval_eval.run_config(questions, cfg, search_fn)
        per_q += recs
        summaries[cfg.name] = retrieval_eval.summarize(recs)
    best = retrieval_eval.best_config(summaries)

    answer_metrics: dict[str, dict] = {}
    if answers != "none":
        from support_rag.config import get_settings
        from support_rag.llm.factory import get_judge_llm

        judge_llm = judge_llm or get_judge_llm()
        conc = get_settings().llm_max_concurrency
        names = [best] if answers == "best" else list(summaries)
        cfgs = {c.name: c for c in retrieval_eval.all_configs(strategies, rerank)}
        for name in names:
            print(f"[answers] {name}", file=sys.stderr)
            recs, ju = answer_eval.run_answers(
                questions,
                cfgs[name],
                judge_llm,
                answer_fn=answer_fn,
                top_score_fn=answer_eval.top_score_from_search(search_fn),
                max_concurrency=conc,
            )
            per_q += recs
            answer_metrics[name] = answer_eval.compute_answer_metrics(recs, ju)

    metrics = {
        "meta": build_meta(len(questions), subset),
        "type_counts": type_counts(questions),
        "best_config": best,
        "retrieval": summaries,
        "answers": answer_metrics,
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    with (out / "per_question.jsonl").open("w") as f:
        for r in per_q:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if write_report_file:
        write_report(metrics)
    print(f"results: {out}", file=sys.stderr)
    return metrics


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.run")
    ap.add_argument("--strategies", default="fixed,recursive,semantic")
    ap.add_argument("--rerank", choices=["on", "off", "both"], default="both")
    ap.add_argument("--answers", choices=["none", "best", "all"], default="best")
    ap.add_argument("--subset", type=int, default=None, help="stratified subset size, e.g. 40")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    m = run(a.strategies.split(","), a.rerank, a.answers, a.subset, a.out)
    best = m["retrieval"][m["best_config"]]["overall"]
    print(f"best: {m['best_config']}  nDCG@10={best['ndcg@10']}  Recall@5={best['recall@5']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

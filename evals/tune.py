"""python -m evals.tune <results_dir> [--min-coverage 0.9]

Pick the ABSTAIN_THRESHOLD maximising abstention F1 while answerable coverage >= 90%,
using the top (rerank) score stored per question by the answer eval.
Rule: abstain when top_score < threshold."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_answer_records(results_dir: Path | str) -> list[dict]:
    recs = []
    for line in (Path(results_dir) / "per_question.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("stage") == "answer":
                recs.append(r)
    return recs


def candidate_thresholds(scores: list[float]) -> list[float]:
    u = sorted(set(scores))
    if not u:
        return [0.0]
    cands = [u[0] - 1e-6]
    cands += [(a + b) / 2 for a, b in zip(u, u[1:], strict=False)]
    cands.append(u[-1] + 1e-6)
    return cands


def evaluate_threshold(recs: list[dict], t: float) -> dict:
    tp = fp = fn = 0
    kept = answerable = 0
    for r in recs:
        s = r.get("top_score")
        abstain = s is None or s < t
        if r["answerable"]:
            answerable += 1
            kept += 0 if abstain else 1
            fp += 1 if abstain else 0
        else:
            tp += 1 if abstain else 0
            fn += 0 if abstain else 1
    p = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * rc / (p + rc) if p + rc else 0.0
    cov = kept / answerable if answerable else 0.0
    return {"threshold": t, "precision": p, "recall": rc, "f1": f1, "coverage": cov}


def recommend(recs: list[dict], min_coverage: float = 0.9) -> dict | None:
    """Best F1 s.t. coverage >= min_coverage; ties -> lower threshold (more coverage)."""
    scores = [r["top_score"] for r in recs if r.get("top_score") is not None]
    rows = [evaluate_threshold(recs, t) for t in candidate_thresholds(scores)]
    ok = [r for r in rows if r["coverage"] >= min_coverage]
    if not ok:
        return None
    return max(ok, key=lambda r: (round(r["f1"], 9), -r["threshold"]))


def tune_vector(strategy: str, min_coverage: float) -> int:
    from support_rag.retrieval.vector import search_vector

    from .dataset import load_questions

    recs = []
    for q in load_questions():
        hits = search_vector(q.question, strategy, 1)
        recs.append({"answerable": q.answerable, "top_score": hits[0].score if hits else 0.0})
    best = recommend(recs, min_coverage)
    if best is None:
        print("no threshold reaches the required coverage")
        return 1
    print(
        f"strategy={strategy} n={len(recs)}\n"
        f"MIN_VECTOR_SIMILARITY={best['threshold']:.4f}  (abstention F1={best['f1']:.3f} "
        f"P={best['precision']:.3f} R={best['recall']:.3f}, coverage={best['coverage']:.3f})"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.tune")
    ap.add_argument("results_dir", nargs="?")
    ap.add_argument("--min-coverage", type=float, default=0.9)
    ap.add_argument(
        "--vector",
        metavar="STRATEGY",
        help="tune MIN_VECTOR_SIMILARITY on the best vector cosine score (needs the DB, no LLM)",
    )
    a = ap.parse_args(argv)
    if a.vector:
        return tune_vector(a.vector, a.min_coverage)
    if not a.results_dir:
        ap.error("results_dir is required unless --vector is given")
    recs = load_answer_records(a.results_dir)
    if not recs:
        print("no answer records in results (run with --answers best)")
        return 2
    cfgs = sorted({r["config"] for r in recs})
    if len(cfgs) > 1:
        print(f"note: several configs found, tuning on {cfgs[0]}")
    recs = [r for r in recs if r["config"] == cfgs[0]]
    best = recommend(recs, a.min_coverage)
    if best is None:
        print("no threshold reaches the required coverage")
        return 1
    print(
        f"config={cfgs[0]} n={len(recs)}\n"
        f"ABSTAIN_THRESHOLD={best['threshold']:.4f}  "
        f"(abstention F1={best['f1']:.3f} P={best['precision']:.3f} R={best['recall']:.3f}, "
        f"answerable coverage={best['coverage']:.3f})"
    )
    if "norerank" in cfgs[0]:
        print("warning: scores are RRF scores, not rerank scores; tune on a +rerank config")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

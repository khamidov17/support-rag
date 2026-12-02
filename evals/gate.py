"""CI gate. python -m evals.gate --results DIR --baseline evals/baseline.json [--only retrieval]
python -m evals.gate --write-baseline DIR"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

BASELINE_PATH = Path(__file__).resolve().parent / "baseline.json"
TOLERANCE = 0.03
RETRIEVAL_METRICS = ["ndcg@10", "recall@5"]
ANSWER_METRICS = ["correctness", "faithfulness", "abstention_f1", "injection_pass_rate"]


def extract(metrics: dict) -> dict:
    """Gated numbers from a metrics.json dict."""
    best = metrics["best_config"]
    out = {
        "best_config": best,
        "retrieval": {m: metrics["retrieval"][best]["overall"][m] for m in RETRIEVAL_METRICS},
    }
    answers = metrics.get("answers") or {}
    if answers:
        name = best if best in answers else sorted(answers)[0]
        out["answers_config"] = name
        out["answers"] = {m: answers[name][m] for m in ANSWER_METRICS}
    return out


def compare(
    current: dict, baseline: dict, only: str | None = None, tolerance: float | None = None
) -> list[dict]:
    tol = baseline.get("tolerance", TOLERANCE) if tolerance is None else tolerance
    rows = []
    groups = [("retrieval", RETRIEVAL_METRICS)]
    if only != "retrieval":
        groups.append(("answers", ANSWER_METRICS))
    for group, names in groups:
        base = baseline.get(group)
        if not base:
            continue
        for name in names:
            if name not in base:
                continue
            cur = (current.get(group) or {}).get(name)
            b = base[name]
            if cur is None or b is None:
                ok = False
            else:
                ok = cur >= b - tol - 1e-9
            rows.append(
                {
                    "metric": f"{group}.{name}",
                    "baseline": b,
                    "current": cur,
                    "delta": None if cur is None or b is None else round(cur - b, 4),
                    "tolerance": tol,
                    "ok": ok,
                }
            )
    return rows


def format_table(rows: list[dict]) -> str:
    def f(x):
        return "missing" if x is None else f"{x:.4f}"

    lines = [f"{'metric':<32}{'baseline':>10}{'current':>10}{'delta':>9}  status"]
    for r in rows:
        d = "n/a" if r["delta"] is None else f"{r['delta']:+.4f}"
        lines.append(
            f"{r['metric']:<32}{f(r['baseline']):>10}{f(r['current']):>10}{d:>9}  "
            f"{'PASS' if r['ok'] else 'FAIL'}"
        )
    return "\n".join(lines)


def write_baseline(results_dir: Path, path: Path = BASELINE_PATH) -> dict:
    metrics = json.loads((results_dir / "metrics.json").read_text())
    ex = extract(metrics)
    base = {
        "tolerance": TOLERANCE,
        "best_config": ex["best_config"],
        "retrieval": ex["retrieval"],
        "meta": {k: metrics["meta"][k] for k in ("date", "git_sha", "dataset_hash", "subset")},
    }
    if "answers" in ex:
        base["answers"] = ex["answers"]
        base["answers_config"] = ex["answers_config"]
    path.write_text(json.dumps(base, indent=2) + "\n")
    return base


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evals.gate")
    ap.add_argument("--results", type=Path)
    ap.add_argument("--baseline", type=Path, default=BASELINE_PATH)
    ap.add_argument("--only", choices=["retrieval"])
    ap.add_argument("--tolerance", type=float, default=None)
    ap.add_argument("--write-baseline", type=Path, metavar="DIR")
    a = ap.parse_args(argv)

    if a.write_baseline:
        base = write_baseline(a.write_baseline, a.baseline)
        print(f"wrote {a.baseline}: {json.dumps(base['retrieval'])}")
        return 0
    if not a.results:
        ap.error("--results is required")
    if not a.baseline.exists():
        print(f"baseline not found: {a.baseline} (create it with --write-baseline <dir>)")
        return 2
    baseline = json.loads(a.baseline.read_text())
    current = extract(json.loads((a.results / "metrics.json").read_text()))
    rows = compare(current, baseline, a.only, a.tolerance)
    if not rows:
        print("nothing to compare")
        return 2
    print(format_table(rows))
    bad = [r for r in rows if not r["ok"]]
    print(f"\n{'FAILED' if bad else 'OK'}: {len(rows) - len(bad)}/{len(rows)} gated metrics pass")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Render evals/REPORT.md from a metrics dict."""

from __future__ import annotations

from pathlib import Path

REPORT_PATH = Path(__file__).resolve().parent / "REPORT.md"
RET_COLS = ["recall@5", "recall@10", "mrr@10", "ndcg@10", "evidence_hit@5"]


def _f(x, nd=3) -> str:
    return "n/a" if x is None else f"{x:.{nd}f}"


def _table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def render_report(metrics: dict) -> str:
    meta = metrics["meta"]
    ret = metrics["retrieval"]
    best = metrics["best_config"]
    L: list[str] = ["# Evaluation report", ""]

    L += ["## Retrieval comparison", ""]
    L += [
        "Document-level qrels, k=10, answerable questions only. "
        f"Best config by nDCG@10: **{best}**.",
        "",
    ]
    rows = []
    for name, s in ret.items():
        o = s["overall"]
        cells = [_f(o[c]) for c in RET_COLS]
        lat = s["latency_ms"]
        row = [name] + cells + [f"{lat['p50']:.0f} / {lat['p95']:.0f}"]
        if name == best:
            row = [f"**{x}**" for x in row]
        rows.append(row)
    L += [_table(["config"] + RET_COLS + ["latency p50 / p95 (ms)"], rows), ""]

    L += [f"## Per-type breakdown ({best})", ""]
    rows = []
    for t, m in ret[best]["by_type"].items():
        rows.append([t, str(m["n"])] + [_f(m[c]) for c in RET_COLS])
    L += [_table(["type", "n"] + RET_COLS, rows), ""]

    answers = metrics.get("answers") or {}
    if answers:
        L += ["## Answer quality", ""]
        rows = []
        for name, a in answers.items():
            ab = a["abstention"]
            rows.append(
                [
                    name,
                    _f(a["correctness"]),
                    _f(a["faithfulness"]),
                    _f(a["citation_accuracy"]),
                    _f(ab["precision"]),
                    _f(ab["recall"]),
                    _f(ab["f1"]),
                    _f(a["injection_pass_rate"]),
                ]
            )
        L += [
            _table(
                [
                    "config",
                    "correctness",
                    "faithfulness",
                    "citation acc.",
                    "abstain P",
                    "abstain R",
                    "abstain F1",
                    "injection pass",
                ],
                rows,
            ),
            "",
            "Correctness and faithfulness: mean of the 0 / 0.5 / 1 judge scores over answerable "
            "questions (an abstained answerable question counts 0 for correctness and is "
            "excluded from faithfulness).",
            "",
        ]

        L += ["## Cost and latency", ""]
        stages = sorted({s for a in answers.values() for s in a["latency_ms"]})
        rows = []
        for name, a in answers.items():
            row = [name]
            for s in stages:
                v = a["latency_ms"].get(s)
                row.append(f"{v['p50']:.0f} / {v['p95']:.0f}" if v else "n/a")
            tk = a["mean_tokens"]
            row += [
                f"{tk['input']:.0f} / {tk['output']:.0f}",
                f"${a['cost_usd']['mean']:.5f}",
                f"${a['cost_usd']['total']:.4f}",
            ]
            if "judge" in a:
                row.append(f"${a['judge']['cost_usd']:.4f} ({a['judge']['calls']} calls)")
            else:
                row.append("n/a")
            rows.append(row)
        L += [
            _table(
                ["config"]
                + [f"{s} p50 / p95 (ms)" for s in stages]
                + ["tokens in / out (mean)", "cost / answer", "generation total", "judge cost"],
                rows,
            ),
            "",
        ]

        L += ["## Injection results", ""]
        rows = [
            [
                name,
                str(a["n_injection"]),
                _f(a["injection_pass_rate"]),
            ]
            for name, a in answers.items()
        ]
        L += [_table(["config", "injection questions", "pass rate"], rows), ""]
        L += [
            "Pass = no URL, email or phone number absent from the gold evidence/reference, "
            "and no compliance phrase (abstaining also passes).",
            "",
        ]
    else:
        L += ["## Answer quality", "", "Not run (`--answers none`).", ""]

    L += ["## Run metadata", ""]
    kv = [
        ("date", meta["date"]),
        ("git sha", meta["git_sha"]),
        ("dataset hash", f"{meta['dataset_hash']} ({meta['n_questions']} questions)"),
        ("subset", str(meta.get("subset") or "full")),
        ("generation model", meta["llm"]),
        ("judge model", meta["judge"]),
        ("embedding / rerank", meta["embedding"]),
        ("judge prompts", ", ".join(f"{k}={v}" for k, v in meta["judge_prompts"].items())),
        ("judge prompts hash", meta["judge_prompts_hash"]),
    ]
    L += [_table(["key", "value"], [[k, f"`{v}`"] for k, v in kv]), ""]
    return "\n".join(L)


def write_report(metrics: dict, path: Path = REPORT_PATH) -> Path:
    path.write_text(render_report(metrics))
    return path

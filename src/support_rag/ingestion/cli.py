"""CLI: python -m support_rag.ingestion.cli {ingest,stats,reset} ..."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections import defaultdict
from pathlib import Path

import psycopg

from ..config import get_settings
from .chunkers import STRATEGIES
from .parsers import parse_file
from .pipeline import ingest_document

log = logging.getLogger("ingest")


def collect_files(corpus: Path, include_injection: bool = False) -> list[Path]:
    files: list[Path] = []
    files += sorted((corpus / "articles").rglob("*.md"))
    files += sorted((corpus / "tickets").glob("*.json"))
    files += sorted((corpus / "pdfs").glob("*.pdf"))
    if include_injection:
        files += sorted((corpus.parent / "eval" / "injection_docs").glob("*.md"))
    return files


def _table(rows: list[list[str]]) -> str:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]

    def fmt(r: list[str]) -> str:
        return "  ".join(
            c.ljust(w) if i == 0 else c.rjust(w)
            for i, (c, w) in enumerate(zip(r, widths, strict=True))
        )

    sep = "  ".join("-" * w for w in widths)
    return "\n".join([fmt(rows[0]), sep, *[fmt(r) for r in rows[1:]]])


def cmd_ingest(args: argparse.Namespace) -> int:
    from ..db import migrate
    from ..embeddings import get_embedder

    strategies = [s.strip() for s in args.strategies.split(",") if s.strip()]
    bad = [s for s in strategies if s not in STRATEGIES]
    if bad:
        print(f"unknown strategies: {bad}", file=sys.stderr)
        return 2
    corpus = Path(args.corpus)
    files = collect_files(corpus, args.include_injection)
    if not files:
        print(f"no files found under {corpus}", file=sys.stderr)
        return 2
    migrate()
    embedder = get_embedder()
    totals: dict[str, int] = defaultdict(int)
    by_type: dict[str, int] = defaultdict(int)
    errors: list[tuple[Path, str]] = []
    t0 = time.perf_counter()
    for i, f in enumerate(files, 1):
        try:
            doc = parse_file(str(f), f.read_bytes())
            counts = ingest_document(doc, strategies, embedder, force=args.force)
            for s, n in counts.items():
                totals[s] += n
            by_type[doc.source_type] += 1
            log.info(
                "[%d/%d] %s -> %s",
                i,
                len(files),
                doc.id,
                " ".join(f"{s}={n}" for s, n in counts.items()),
            )
        except Exception as e:  # keep going, report at the end
            log.error("[%d/%d] %s FAILED: %s", i, len(files), f, e)
            errors.append((f, str(e)))
    elapsed = time.perf_counter() - t0
    print()
    rows = [["strategy", "chunks"], *[[s, str(totals[s])] for s in strategies]]
    print(_table(rows))
    print(
        f"\ndocs ingested: {sum(by_type.values())} "
        f"({', '.join(f'{k}={v}' for k, v in sorted(by_type.items()))}); "
        f"failed: {len(errors)}; time: {elapsed:.1f}s"
    )
    for f, e in errors:
        print(f"  FAILED {f}: {e}")
    return 1 if errors else 0


def cmd_stats(_: argparse.Namespace) -> int:
    with psycopg.connect(get_settings().database_url) as conn:
        docs = conn.execute(
            "SELECT source_type, count(*) FROM documents GROUP BY 1 ORDER BY 1"
        ).fetchall()
        chunks = conn.execute(
            "SELECT strategy, count(*), round(avg(token_count)), "
            "count(*) FILTER (WHERE jsonb_array_length(metadata->'injection_risk') > 0) "
            "FROM chunks GROUP BY 1 ORDER BY 1"
        ).fetchall()
    print(_table([["source_type", "docs"], *[[a, str(b)] for a, b in docs]]))
    print()
    print(
        _table(
            [
                ["strategy", "chunks", "avg_tokens", "flagged"],
                *[[a, str(b), str(c), str(d)] for a, b, c, d in chunks],
            ]
        )
    )
    return 0


def cmd_reset(args: argparse.Namespace) -> int:
    if not args.yes:
        ans = input(f"Delete ALL documents and chunks in {get_settings().database_url}? [y/N] ")
        if ans.strip().lower() != "y":
            print("aborted")
            return 1
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        conn.execute("TRUNCATE chunks, documents, ingest_jobs RESTART IDENTITY CASCADE")
    print("reset done")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="support_rag.ingestion.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("ingest", help="ingest a corpus directory")
    pi.add_argument("corpus", help="e.g. data/corpus")
    pi.add_argument("--strategies", default=",".join(STRATEGIES))
    pi.add_argument(
        "--include-injection", action="store_true", help="also ingest data/eval/injection_docs"
    )
    pi.add_argument(
        "--force", action="store_true", help="re-chunk and re-embed even if content is unchanged"
    )
    pi.set_defaults(fn=cmd_ingest)
    ps = sub.add_parser("stats", help="docs and chunks per strategy")
    ps.set_defaults(fn=cmd_stats)
    pr = sub.add_parser("reset", help="delete all documents/chunks/jobs")
    pr.add_argument("-y", "--yes", action="store_true")
    pr.set_defaults(fn=cmd_reset)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

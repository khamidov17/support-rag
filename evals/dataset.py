"""Load and validate eval questions; deterministic stratified subsets."""

from __future__ import annotations

import hashlib
import json
import random
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_PATH = ROOT / "data" / "eval" / "questions.jsonl"
EVALS_DIR = Path(__file__).resolve().parent

TYPES = ("factual", "procedural", "multi_hop", "ticket", "unanswerable", "injection")
DIFFICULTIES = ("easy", "medium", "hard")
SUBSET_SEED = 13


class DatasetError(ValueError):
    pass


@dataclass
class Question:
    id: str
    question: str
    answer: str
    source_ids: list[str]
    evidence: list[str]
    answerable: bool
    type: str
    difficulty: str = "medium"
    extra: dict = field(default_factory=dict)


def _parse(line: str, lineno: int) -> Question:
    try:
        d = json.loads(line)
    except json.JSONDecodeError as e:
        raise DatasetError(f"line {lineno}: invalid JSON: {e}") from e
    for key in ("id", "question", "answer", "source_ids", "evidence", "answerable", "type"):
        if key not in d:
            raise DatasetError(f"line {lineno}: missing field {key!r}")
    q = Question(
        id=d["id"],
        question=d["question"],
        answer=d["answer"],
        source_ids=list(d["source_ids"]),
        evidence=list(d["evidence"]),
        answerable=bool(d["answerable"]),
        type=d["type"],
        difficulty=d.get("difficulty", "medium"),
    )
    if q.type not in TYPES:
        raise DatasetError(f"{q.id}: unknown type {q.type!r}")
    if q.difficulty not in DIFFICULTIES:
        raise DatasetError(f"{q.id}: unknown difficulty {q.difficulty!r}")
    if not q.question.strip():
        raise DatasetError(f"{q.id}: empty question")
    if q.answerable and not q.source_ids:
        raise DatasetError(f"{q.id}: answerable question without source_ids")
    if not q.answerable and (q.source_ids or q.evidence):
        raise DatasetError(f"{q.id}: unanswerable question must have no source_ids/evidence")
    if q.type == "unanswerable" and q.answerable:
        raise DatasetError(f"{q.id}: type unanswerable but answerable=true")
    return q


def load_questions(path: Path | str = QUESTIONS_PATH) -> list[Question]:
    out: list[Question] = []
    seen: set[str] = set()
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        q = _parse(line, i)
        if q.id in seen:
            raise DatasetError(f"duplicate id {q.id}")
        seen.add(q.id)
        out.append(q)
    if not out:
        raise DatasetError("no questions")
    return out


def dataset_hash(path: Path | str = QUESTIONS_PATH) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def _allocate(counts: dict[str, int], n: int) -> dict[str, int]:
    """Largest-remainder proportional allocation of n slots over the type counts."""
    total = sum(counts.values())
    exact = {t: n * c / total for t, c in counts.items()}
    alloc = {t: int(v) for t, v in exact.items()}
    rest = n - sum(alloc.values())
    order = sorted(counts, key=lambda t: (-(exact[t] - alloc[t]), t))
    for t in order[:rest]:
        alloc[t] += 1
    return alloc


def stratified_subset(questions: list[Question], n: int, seed: int = SUBSET_SEED) -> list[Question]:
    """Fixed-seed subset of n questions keeping the type proportions. Original order kept."""
    if n >= len(questions):
        return list(questions)
    by_type: dict[str, list[Question]] = defaultdict(list)
    for q in questions:
        by_type[q.type].append(q)
    alloc = _allocate({t: len(v) for t, v in by_type.items()}, n)
    rng = random.Random(seed)
    chosen: set[str] = set()
    for t in sorted(by_type):
        ids = sorted(q.id for q in by_type[t])
        chosen.update(rng.sample(ids, alloc[t]))
    return [q for q in questions if q.id in chosen]


def subset_path(n: int) -> Path:
    return EVALS_DIR / f"subset{n}.txt"


def select(questions: list[Question], subset: int | None) -> list[Question]:
    """Full set when subset is None; otherwise the committed subset file (created if missing)."""
    if not subset:
        return questions
    path = subset_path(subset)
    if path.exists():
        ids = [x.strip() for x in path.read_text().split() if x.strip()]
        known = {q.id for q in questions}
        if len(ids) == subset and set(ids) <= known:
            idset = set(ids)
            return [q for q in questions if q.id in idset]
    sub = stratified_subset(questions, subset)
    path.write_text("\n".join(q.id for q in sub) + "\n")
    return sub


def type_counts(questions: list[Question]) -> dict[str, int]:
    c: dict[str, int] = defaultdict(int)
    for q in questions:
        c[q.type] += 1
    return {t: c[t] for t in TYPES if t in c}

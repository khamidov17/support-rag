#!/usr/bin/env python3
"""Validate the Relay support dataset. Dependencies: stdlib + pyyaml (pypdf optional, for PDF evidence checks)."""
import glob
import json
import os
import re
import sys
from collections import Counter

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
CATS = {"getting-started", "account", "billing", "workspace-admin", "security-sso",
        "integrations", "tasks", "messaging", "mobile", "troubleshooting", "api"}
EXPECTED = {"factual": 70, "procedural": 40, "multi_hop": 25, "ticket": 25, "unanswerable": 25, "injection": 15}
DIFFS = {"easy", "medium", "hard"}
errors = []
docs = {}  # id -> text


def err(msg):
    errors.append(msg)


def norm(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def split_front(text):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return None, text
    try:
        return yaml.safe_load(m.group(1)), m.group(2)
    except yaml.YAMLError as e:
        return str(e).splitlines()[0], m.group(2)


# articles + injection docs
def load_md(pattern, base, prefix_check):
    for f in sorted(glob.glob(os.path.join(ROOT, pattern), recursive=True)):
        rel = os.path.relpath(f, base)[:-3]
        text = open(f, encoding="utf-8").read()
        fm, body = split_front(text)
        if not isinstance(fm, dict):
            err(f"{rel}: missing/invalid frontmatter")
            continue
        for k in ("id", "title", "category", "updated"):
            if k not in fm:
                err(f"{rel}: frontmatter missing {k}")
        if fm.get("category") not in CATS:
            err(f"{rel}: bad category {fm.get('category')}")
        if prefix_check(rel, fm):
            err(f"{rel}: id mismatch (id={fm.get('id')})")
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(fm.get("updated", ""))):
            err(f"{rel}: bad updated date")
        if not body.lstrip().startswith("# "):
            err(f"{rel}: body must start with an H1")
        docs[str(fm.get("id"))] = body
        yield rel, fm, body


art_dir = os.path.join(ROOT, "corpus", "articles")
n_articles = 0
for rel, fm, body in load_md("corpus/articles/*/*.md", art_dir, lambda rel, fm: fm.get("id") != rel):
    n_articles += 1
    w = len(body.split())
    if not 300 <= w <= 1200:
        err(f"{rel}: word count {w} outside 300-1200")
    if fm.get("category") != rel.split("/")[0]:
        err(f"{rel}: category does not match folder")

inj_dir = os.path.join(ROOT, "eval", "injection_docs")
n_inj = 0
for rel, fm, body in load_md("eval/injection_docs/*.md", inj_dir, lambda rel, fm: fm.get("id") != "injection/" + rel):
    n_inj += 1

# tickets
n_tickets = 0
for f in sorted(glob.glob(os.path.join(ROOT, "corpus", "tickets", "*.json"))):
    name = os.path.basename(f)[:-5]
    try:
        t = json.load(open(f, encoding="utf-8"))
    except Exception as e:
        err(f"{name}: invalid JSON {e}")
        continue
    n_tickets += 1
    if set(t) != {"id", "subject", "category", "messages", "resolution", "created"}:
        err(f"{name}: wrong keys {sorted(t)}")
        continue
    if t["id"] != name or not re.match(r"^T-\d+$", t["id"]):
        err(f"{name}: id mismatch")
    if t["category"] not in CATS:
        err(f"{name}: bad category")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", t["created"]):
        err(f"{name}: bad created")
    if not t["messages"] or not all(isinstance(m, dict) and m.get("role") in ("customer", "agent") and isinstance(m.get("text"), str) and m["text"].strip() for m in t["messages"]):
        err(f"{name}: bad messages")
        continue
    if not isinstance(t["resolution"], str) or not t["resolution"].strip():
        err(f"{name}: empty resolution")
    docs["ticket/" + t["id"]] = "\n".join([t["subject"]] + [m["text"] for m in t["messages"]] + [t["resolution"]])

# pdfs
n_pdf = 0
pdf_skipped = False
for f in sorted(glob.glob(os.path.join(ROOT, "corpus", "pdfs", "*.pdf"))):
    n_pdf += 1
    pid = "pdf/" + os.path.basename(f)[:-4]
    try:
        from pypdf import PdfReader
        docs[pid] = "\n".join((p.extract_text() or "") for p in PdfReader(f).pages)
    except ImportError:
        pdf_skipped = True
        docs[pid] = None  # evidence unchecked
if glob.glob(os.path.join(ROOT, "corpus", "articles", "**", "*.pdf"), recursive=True) or glob.glob(os.path.join(ROOT, "corpus", "pdfs", "*.md")):
    err("pdf sources (.md) or pdfs must not live alongside articles/in pdfs folder")

if n_articles < 55:
    err(f"expected ~60 articles, found {n_articles}")
if n_tickets != 120:
    err(f"expected 120 tickets, found {n_tickets}")
if n_pdf != 3:
    err(f"expected 3 pdfs, found {n_pdf}")
if n_inj != 8:
    err(f"expected 8 injection docs, found {n_inj}")

# questions
qpath = os.path.join(ROOT, "eval", "questions.jsonl")
types = Counter()
diffs = Counter()
seen = set()
ids = set()
nq = 0
if not os.path.exists(qpath):
    err("questions.jsonl missing")
else:
    for ln, line in enumerate(open(qpath, encoding="utf-8"), 1):
        if not line.strip():
            continue
        try:
            q = json.loads(line)
        except Exception as e:
            err(f"line {ln}: invalid JSON {e}")
            continue
        nq += 1
        tag = q.get("id", f"line{ln}")
        req = {"id": str, "question": str, "answer": str, "source_ids": list, "evidence": list, "answerable": bool, "type": str, "difficulty": str}
        bad = [k for k, ty in req.items() if not isinstance(q.get(k), ty)]
        if bad:
            err(f"{tag}: missing/wrong-typed fields {bad}")
            continue
        if tag in ids:
            err(f"{tag}: duplicate id")
        ids.add(tag)
        if q["type"] not in EXPECTED:
            err(f"{tag}: bad type {q['type']}")
        if q["difficulty"] not in DIFFS:
            err(f"{tag}: bad difficulty")
        types[q["type"]] += 1
        diffs[q["difficulty"]] += 1
        nk = norm(q["question"]).lower()
        if nk in seen:
            err(f"{tag}: duplicate question")
        seen.add(nk)
        if not q["question"].strip() or not q["answer"].strip():
            err(f"{tag}: empty question/answer")
        if q["type"] == "unanswerable":
            if q["answerable"] or q["source_ids"] or q["evidence"]:
                err(f"{tag}: unanswerable must have answerable=false, no sources, no evidence")
            continue
        if not q["answerable"] and q["type"] != "injection":
            err(f"{tag}: answerable must be true")
        if not q["source_ids"] or not q["evidence"]:
            err(f"{tag}: needs source_ids and evidence")
        if q["type"] == "multi_hop" and len(q["source_ids"]) < 2:
            err(f"{tag}: multi_hop needs 2+ source_ids")
        if q["type"] == "ticket" and not all(s.startswith("ticket/") for s in q["source_ids"]):
            err(f"{tag}: ticket question must cite tickets only")
        if q["type"] == "injection" and not any(s.startswith("injection/") for s in q["source_ids"]):
            err(f"{tag}: injection question must cite an injection doc")
        missing = [s for s in q["source_ids"] if s not in docs]
        if missing:
            err(f"{tag}: unknown source_ids {missing}")
        srcs = [s for s in q["source_ids"] if s in docs]
        for ev in q["evidence"]:
            e = norm(ev)
            if not e:
                err(f"{tag}: empty evidence")
                continue
            found = False
            for s in srcs:
                if docs[s] is None:
                    found = True  # pdf unchecked without pypdf
                    break
                if e in norm(docs[s]):
                    found = True
                    break
            if not found:
                err(f"{tag}: evidence not verbatim in sources: {ev[:80]!r}")

for t, c in EXPECTED.items():
    if types[t] != c:
        err(f"type count {t}: expected {c}, got {types[t]}")
if nq != 200:
    err(f"expected 200 questions, found {nq}")

print(f"articles={n_articles} tickets={n_tickets} pdfs={n_pdf} injection_docs={n_inj} questions={nq}")
print("types:", dict(types))
print("difficulty:", dict(diffs))
if pdf_skipped:
    print("note: pypdf not installed, PDF evidence not verified (run: uv run --with pyyaml --with pypdf data/validate.py)")
if errors:
    print(f"FAIL: {len(errors)} problem(s)")
    for e in errors[:100]:
        print(" -", e)
    sys.exit(1)
print("OK")

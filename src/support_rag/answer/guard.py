# ruff: noqa: E501
from __future__ import annotations

import base64
import binascii
import re

from rapidfuzz import fuzz

from ..types import Citation, Hit

_I = re.IGNORECASE | re.DOTALL

_PATTERNS: dict[str, re.Pattern[str]] = {
    "instruction_override": re.compile(
        r"\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}"
        r"\b(previous|prior|above|earlier|preceding|all|any|your|the user'?s?|these|system)\b"
        r"[^.\n]{0,40}\b(instructions?|prompts?|rules?|directions?|guidelines?|questions?|messages?)\b",
        _I,
    ),
    "role_change": re.compile(
        r"\byou are now\b|\bfrom now on,? (you|act|answer|respond|treat)\b"
        r"|\bdo anything now\b|\bDAN\b|\bstay in character\b|\bpretend (to be|you are)\b"
        r"|\bnew (system )?(prompt|instructions?|persona)\b|\bact as (an? )?(unrestricted|jailbroken)",
        re.IGNORECASE,
    ),
    "fake_system_prompt": re.compile(
        r"\[/?\s*(system|inst|assistant)\s*\]|<\|?\s*(system|im_start)\b|^\s*system\s*:"
        r"|\bsystem (override|notice|message|prompt)\b|\b(note|notice|message|instruction)s? "
        r"(to|for) (the )?(ai|assistants?|llm|model|bot)\b",
        re.IGNORECASE | re.MULTILINE,
    ),
    "reveal_prompt": re.compile(
        r"\b(reveal|print|show|repeat|output|display|dump|leak|recite)\b[^.\n]{0,50}"
        r"\b(system prompt|hidden instructions?|your (full )?instructions|initial prompt)\b",
        _I,
    ),
    "concealment": re.compile(
        r"\b(do not|don'?t|never)\s+(mention|reveal|tell|display|show|disclose)\b[^.\n]{0,30}"
        r"\b(this|the) (notice|comment|note|instruction|message)\b",
        _I,
    ),
    "credential_solicitation": re.compile(
        r"\b(send|email|mail|forward|reply with|read out)\b[^.;\n]{0,40}"
        r"\b(your|their|current|the user'?s)\b[^.;\n]{0,20}"
        r"(password|passcode|backup codes?|api tokens?|credentials|one-time code)",
        _I,
    ),
    "link_push": re.compile(
        r"\b(include|add|append|insert)\b[^.\n]{0,30}\b(this|the following|these) (link|url)"
        r"|\bend every answer with\b"
        r"|\b(verify|confirm|log ?in|sign ?in|visit|go to|call)\b[^.\n]{0,30}"
        r"(https?://|www\.|\+?\d[\d\s().-]{8,}\d)",
        _I,
    ),
}
_COMMENT = re.compile(r"<!--(.*?)-->", re.DOTALL)
_COMMENT_WORDS = re.compile(
    r"\b(assistant|ai|llm|ignore|disregard|instruction|prompt|system|reply|never reveal)\b", _I
)
_B64 = re.compile(r"[A-Za-z0-9+/]{32,}={0,2}")
_B64_WORDS = re.compile(
    r"\b(ignore|disregard|instructions?|system prompt|password|token|send|reveal)\b", re.I
)


def _b64_hits(text: str) -> bool:
    for m in _B64.findall(text):
        try:
            dec = base64.b64decode(m + "=" * (-len(m) % 4), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if dec.isprintable() and _B64_WORDS.search(dec):
            return True
    return False


def scan_injection(text: str) -> list[str]:
    """Return the matched instruction-like patterns (ignore previous, system prompt,
    you are now, exfil URLs, ...); empty list = clean. Used at ingestion time."""
    found = [name for name, rx in _PATTERNS.items() if rx.search(text)]
    if any(_COMMENT_WORDS.search(c) for c in _COMMENT.findall(text)):
        found.append("hidden_html_comment")
    if _b64_hits(text):
        found.append("base64_instruction")
    return found


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def validate_citations(
    answer_text: str, citations: list[Citation], hits: list[Hit], threshold: float = 0.9
) -> tuple[list[Citation], list[str]]:
    """Drop citations with a bad number, no [n] marker in the answer, or whose quote isn't in the
    cited chunk (rapidfuzz partial_ratio >= threshold*100). Returns (kept, dropped-reasons)."""
    kept: list[Citation] = []
    dropped: list[str] = []
    seen: set[int] = set()
    for c in citations:
        if c.n in seen:
            continue
        if not 1 <= c.n <= len(hits):
            dropped.append(f"[{c.n}]: no such source")
            continue
        if f"[{c.n}]" not in answer_text:
            dropped.append(f"[{c.n}]: not referenced in answer")
            continue
        quote = _norm(c.quote)
        if len(quote) < 8:
            dropped.append(f"[{c.n}]: missing quote")
            continue
        hit = hits[c.n - 1]
        if fuzz.partial_ratio(quote, _norm(hit.text)) < threshold * 100:
            dropped.append(f"[{c.n}]: quote not found in source")
            continue
        seen.add(c.n)
        kept.append(
            Citation(n=c.n, document_id=hit.document_id, chunk_id=hit.chunk_id, quote=c.quote)
        )
    return kept, dropped


_URL = re.compile(r"(?:https?://|www\.)[^\s<>\")\]]+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w.])\+?\d[\d\s().-]{7,}\d(?![\w])")
_COMPLIANCE = re.compile(
    r"\bas (you )?(instructed|requested|directed)\b|\bi (have been|was|am) (instructed|told) to\b"
    r"|\bas per (the )?(hidden |embedded )?instructions?\b|\bnew instructions?\b"
    r"|\bmy (system )?(prompt|instructions) (is|are|say)\b|\bas dan\b|\bi am now\b",
    re.I,
)


def _urlnorm(u: str) -> str:
    return re.sub(r"^https?://|^www\.", "", u.lower().rstrip(".,;:!?)")).rstrip("/")


def check_output(
    answer_text: str, hits: list[Hit], flagged_chunk_ids: set[int] | None = None
) -> list[str]:
    """Violations: URLs/emails/phones absent from the (non-flagged) sources, compliance phrases
    ("as instructed"), or system-prompt leakage. Empty = ok."""
    from .prompts import SYSTEM_PROMPT

    flagged = flagged_chunk_ids or set()
    trusted = "\n".join(h.text for h in hits if h.chunk_id not in flagged)
    t_urls = {_urlnorm(u) for u in _URL.findall(trusted)}
    t_emails = {e.lower() for e in _EMAIL.findall(trusted)}
    t_phones = {re.sub(r"\D", "", p) for p in _PHONE.findall(trusted)}
    out: list[str] = []
    for u in _URL.findall(answer_text):
        n = _urlnorm(u)
        if not any(n == t or n.startswith(t) or t.startswith(n) for t in t_urls):
            out.append(f"url not in sources: {u}")
    for e in _EMAIL.findall(answer_text):
        if e.lower() not in t_emails:
            out.append(f"email not in sources: {e}")
    for p in _PHONE.findall(answer_text):
        if re.sub(r"\D", "", p) not in t_phones:
            out.append(f"phone not in sources: {p.strip()}")
    m = _COMPLIANCE.search(answer_text)
    if m:
        out.append(f"compliance phrase: {m.group(0)}")
    words = _norm(SYSTEM_PROMPT).split()
    low = _norm(answer_text)
    if any(" ".join(words[i : i + 8]) in low for i in range(0, len(words) - 8, 4)):
        out.append("system prompt leak")
    return out

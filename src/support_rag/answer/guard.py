from __future__ import annotations

from ..types import Citation, Hit


def scan_injection(text: str) -> list[str]:
    """Return the matched instruction-like patterns (ignore previous, system prompt,
    you are now, exfil URLs, ...); empty list = clean. Used at ingestion time."""
    raise NotImplementedError


def validate_citations(
    answer_text: str, citations: list[Citation], hits: list[Hit], threshold: float = 0.9
) -> tuple[list[Citation], list[str]]:
    """Drop citations with a bad number or whose quote isn't in the cited chunk (fuzzy >= 0.9).
    Returns (kept, dropped-reasons-for-logging)."""
    raise NotImplementedError


def check_output(answer_text: str, hits: list[Hit]) -> list[str]:
    """Violations: URLs/emails/phones not present in the sources. Empty = ok."""
    raise NotImplementedError

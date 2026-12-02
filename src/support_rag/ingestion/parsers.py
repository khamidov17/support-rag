"""Source files -> Document."""

from __future__ import annotations

from ..types import Document


def parse_markdown(text: str, doc_id: str | None = None) -> Document:
    """Markdown with optional YAML frontmatter (id, title, category, updated)."""
    raise NotImplementedError


def parse_pdf(data: bytes, doc_id: str, title: str | None = None) -> Document:
    """PDF bytes -> Document via pypdf."""
    raise NotImplementedError


def parse_url(url: str) -> Document:
    """Fetch with httpx, extract main text with trafilatura."""
    raise NotImplementedError


def parse_ticket(data: dict) -> Document:
    """Ticket JSON (see SPEC) -> Document with id `ticket/<id>`."""
    raise NotImplementedError


def parse_file(filename: str, data: bytes) -> Document:
    """Dispatch on extension: .md, .pdf, .json (ticket)."""
    raise NotImplementedError

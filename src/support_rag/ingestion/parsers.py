"""Source files -> Document."""

from __future__ import annotations

import hashlib
import io
import ipaddress
import json
import re
import socket
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlparse

import httpx
import yaml

from ..types import Document

MAX_URL_BYTES = 2 * 1024 * 1024
URL_TIMEOUT = httpx.Timeout(10.0, connect=5.0)
MAX_REDIRECTS = 5
_FRONT_RE = re.compile(r"\A﻿?---\s*\n(.*?)\n---\s*(?:\n|\Z)(.*)\Z", re.S)


class UnsafeURLError(ValueError):
    """The URL (or a redirect target) points at a non-public address or a bad scheme."""


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _finish(doc: Document) -> Document:
    doc.content_hash = sha256(doc.content)
    return doc


# --------------------------------------------------------------------------- markdown


def _split_frontmatter(text: str) -> tuple[dict, str]:
    m = _FRONT_RE.match(text)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return {}, text
    if not isinstance(meta, dict):
        return {}, text
    return meta, m.group(2)


def _relative_doc_id(path: str) -> str:
    """Path relative to data/corpus/articles (or the bare stem) without `.md`."""
    parts = PurePosixPath(path.replace("\\", "/")).with_suffix("").parts
    if "articles" in parts:
        idx = len(parts) - 1 - parts[::-1].index("articles")
        rel = parts[idx + 1 :]
        if rel:
            return "/".join(rel)
    return parts[-1] if parts else path


def parse_markdown(text: str, doc_id: str | None = None) -> Document:
    """Markdown with optional YAML frontmatter (id, title, category, updated).

    Doc id: frontmatter `id`, else the `doc_id` argument (callers pass the path relative to
    data/corpus/articles without `.md`). `content` is the body without the frontmatter."""
    meta, body = _split_frontmatter(text)
    did = str(meta.get("id") or doc_id or "").strip()
    if not did:
        raise ValueError("markdown document has no id (frontmatter) and no doc_id given")
    title = str(meta.get("title") or "").strip()
    if not title:
        m = re.search(r"^#\s+(.+?)\s*$", body, re.M)
        title = m.group(1) if m else did.rsplit("/", 1)[-1].replace("-", " ")
    extra = {
        k: (str(v) if not isinstance(v, str | int | float | bool) else v)
        for k, v in meta.items()
        if k not in ("id", "title", "category")
    }
    return _finish(
        Document(
            id=did,
            source_type="article" if meta else "markdown",
            title=title,
            content=body.strip("\n") + "\n",
            category=str(meta.get("category") or ""),
            metadata=extra,
        )
    )


# --------------------------------------------------------------------------- pdf

_BULLET_RE = re.compile(r"^\s*(?:[-*•●▪\x7f]\s|\d+[.)]\s+\S)")
_SOFT_WRAP_MIN = 60  # a line at least this long that doesn't end a paragraph was wrapped


def _clean_pdf_text(text: str) -> str:
    """Fix PDF line wrapping: bullet glyphs, hyphenation at line ends, soft line breaks."""
    text = text.replace("\x7f", "• ").replace("­", "")
    text = re.sub(r"[ \t]+", " ", text)
    # join hyphenation: "configu-\nration" -> "configuration" (only before a lowercase letter)
    text = re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "", text)
    lines = [ln.strip() for ln in text.split("\n")]
    out: list[str] = []
    prev_len = 0  # length of the previous *original* line (wrapped lines are full width)
    for ln in lines:
        if not ln:
            out.append("")
            prev_len = 0
            continue
        if out and out[-1] and prev_len >= _SOFT_WRAP_MIN and not _BULLET_RE.match(ln):
            out[-1] = out[-1] + " " + ln
        else:
            out.append(ln)
        prev_len = len(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def parse_pdf(data: bytes, doc_id: str, title: str | None = None) -> Document:
    """PDF bytes -> Document via pypdf. `metadata.pages` = [{page, char_start, char_end}]
    (1-based pages, offsets into `content`)."""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    pages: list[dict] = []
    pos = 0
    for i, page in enumerate(reader.pages, start=1):
        cleaned = _clean_pdf_text(page.extract_text() or "")
        if not cleaned:
            continue
        if parts:
            pos += 2  # "\n\n" separator
        pages.append({"page": i, "char_start": pos, "char_end": pos + len(cleaned)})
        parts.append(cleaned)
        pos += len(cleaned)
    content = "\n\n".join(parts)
    if not title:
        info_title = (reader.metadata.title if reader.metadata else None) or ""
        first = content.split("\n", 1)[0].strip() if content else ""
        title = info_title.strip() or first or doc_id.rsplit("/", 1)[-1]
    return _finish(
        Document(
            id=doc_id,
            source_type="pdf",
            title=title,
            content=content,
            metadata={"pages": pages, "page_count": len(reader.pages)},
        )
    )


# --------------------------------------------------------------------------- url


def _is_public_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip.split("%")[0])
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or (
            isinstance(addr, ipaddress.IPv4Address)
            and addr in ipaddress.ip_network("100.64.0.0/10")
        )
    )


def assert_public_url(url: str) -> None:
    """Raise UnsafeURLError unless the URL is http(s) and every resolved IP is public."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UnsafeURLError(f"unsupported scheme: {parsed.scheme!r}")
    host = parsed.hostname
    if not host:
        raise UnsafeURLError("URL has no host")
    try:
        infos = socket.getaddrinfo(
            host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM
        )
    except socket.gaierror as e:
        raise UnsafeURLError(f"cannot resolve host {host!r}: {e}") from e
    if not infos:
        raise UnsafeURLError(f"cannot resolve host {host!r}")
    for info in infos:
        ip = info[4][0]
        if not _is_public_ip(ip):
            raise UnsafeURLError(f"blocked non-public address {ip} for host {host!r}")


def fetch_url(url: str, client: httpx.Client | None = None) -> tuple[str, str, str]:
    """GET with redirects followed manually so every hop passes the SSRF guard.
    Returns (final_url, content_type, text). Size-capped, with timeouts."""
    own = client is None
    client = client or httpx.Client(timeout=URL_TIMEOUT, follow_redirects=False)
    try:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            assert_public_url(current)
            with client.stream("GET", current, headers={"User-Agent": "support-rag/0.1"}) as r:
                if r.is_redirect:
                    loc = r.headers.get("location")
                    if not loc:
                        raise ValueError("redirect without Location header")
                    current = urljoin(current, loc)
                    continue
                r.raise_for_status()
                ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype and not (ctype.startswith("text/") or "xml" in ctype or "json" in ctype):
                    raise ValueError(f"unsupported content type: {ctype}")
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_URL_BYTES:
                        raise ValueError(f"response larger than {MAX_URL_BYTES} bytes")
                return current, ctype, buf.decode(r.encoding or "utf-8", errors="replace")
        raise ValueError(f"too many redirects (>{MAX_REDIRECTS})")
    finally:
        if own:
            client.close()


def url_doc_id(url: str) -> str:
    return "url/" + hashlib.sha1(url.encode()).hexdigest()[:12]


def parse_url(url: str, client: httpx.Client | None = None) -> Document:
    """Fetch with httpx (SSRF-guarded), extract main text with trafilatura.
    Doc id is `url/<sha1 prefix of the URL>`."""
    import trafilatura

    final_url, ctype, raw = fetch_url(url, client=client)
    if ctype.startswith("text/plain") or "json" in ctype:
        text, title = raw, ""
    else:
        text = (
            trafilatura.extract(
                raw,
                url=final_url,
                include_links=False,
                include_tables=True,
                output_format="markdown",
            )
            or ""
        )
        md = trafilatura.extract_metadata(raw)
        title = (md.title if md and md.title else "") or ""
    text = text.strip()
    if not text:
        raise ValueError(f"no extractable text at {url}")
    parsed = urlparse(final_url)
    if not title:
        m = re.search(r"^#\s+(.+?)\s*$", text, re.M)
        title = m.group(1) if m else (parsed.netloc + parsed.path)
    did = url_doc_id(url)
    return _finish(
        Document(
            id=did,
            source_type="url",
            title=title,
            content=text + "\n",
            url=url,
            metadata={"final_url": final_url, "host": parsed.hostname or ""},
        )
    )


# --------------------------------------------------------------------------- ticket


def parse_ticket(data: dict) -> Document:
    """Ticket JSON (see SPEC) -> Document with id `ticket/<id>`."""
    tid = str(data["id"])
    subject = str(data.get("subject", "")).strip()
    lines = [f"Subject: {subject}", ""]
    for msg in data.get("messages", []):
        role = str(msg.get("role", "")).lower()
        label = "Customer" if role == "customer" else "Agent" if role == "agent" else role.title()
        lines.append(f"{label}: {str(msg.get('text', '')).strip()}")
        lines.append("")
    lines.append(f"Resolution: {str(data.get('resolution', '')).strip()}")
    return _finish(
        Document(
            id=f"ticket/{tid}",
            source_type="ticket",
            title=f"Ticket {tid}: {subject}",
            content="\n".join(lines) + "\n",
            category=str(data.get("category", "")),
            metadata={"ticket_id": tid, "created": str(data.get("created", ""))},
        )
    )


# --------------------------------------------------------------------------- dispatch


def parse_file(filename: str, data: bytes) -> Document:
    """Dispatch on extension: .md, .pdf, .json (ticket). `filename` may be a path; for
    markdown without a frontmatter id the doc id is the path relative to
    `articles/` without `.md`."""
    suffix = PurePosixPath(filename.replace("\\", "/")).suffix.lower()
    if suffix in (".md", ".markdown"):
        return parse_markdown(data.decode("utf-8"), doc_id=_relative_doc_id(filename))
    if suffix == ".pdf":
        stem = PurePosixPath(filename.replace("\\", "/")).stem
        return parse_pdf(data, doc_id=f"pdf/{stem}")
    if suffix == ".json":
        return parse_ticket(json.loads(data.decode("utf-8")))
    raise ValueError(f"unsupported file type: {filename!r} (expected .md, .pdf or .json)")

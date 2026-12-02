from pathlib import Path

import httpx
import pytest

from support_rag.ingestion import parsers
from support_rag.ingestion.parsers import (
    UnsafeURLError,
    assert_public_url,
    parse_file,
    parse_markdown,
    parse_pdf,
    parse_ticket,
    parse_url,
    sha256,
)

DATA = Path(__file__).resolve().parents[1] / "data"

MD = """---
id: billing/change-plan
title: Change your plan
category: billing
updated: 2026-10-01
---
# Change your plan

Body text.
"""


def test_markdown_frontmatter():
    d = parse_markdown(MD)
    assert d.id == "billing/change-plan"
    assert d.title == "Change your plan"
    assert d.category == "billing"
    assert d.metadata["updated"] == "2026-10-01"
    assert d.content.startswith("# Change your plan")
    assert d.content_hash == sha256(d.content)


def test_markdown_id_from_path_without_frontmatter():
    d = parse_file("data/corpus/articles/api/rate-limits.md", b"# Rate limits\n\nText.\n")
    assert d.id == "api/rate-limits"
    assert d.title == "Rate limits"


def test_real_article():
    p = next((DATA / "corpus/articles").rglob("*.md"))
    d = parse_file(str(p), p.read_bytes())
    assert d.id == str(p.relative_to(DATA / "corpus/articles").with_suffix(""))
    assert d.title and d.content


def test_ticket():
    d = parse_ticket(
        {
            "id": "T-1",
            "subject": "Cannot login",
            "category": "account",
            "messages": [
                {"role": "customer", "text": "help"},
                {"role": "agent", "text": "try this"},
            ],
            "resolution": "reset",
            "created": "2026-01-01",
        }
    )
    assert d.id == "ticket/T-1"
    assert d.source_type == "ticket"
    assert "Subject: Cannot login" in d.content
    assert "Customer: help" in d.content and "Agent: try this" in d.content
    assert d.content.rstrip().endswith("Resolution: reset")


def test_pdf_real():
    p = DATA / "corpus/pdfs/service-level-agreement.pdf"
    d = parse_file(str(p), p.read_bytes())
    assert d.id == "pdf/service-level-agreement"
    assert d.source_type == "pdf"
    pages = d.metadata["pages"]
    assert [x["page"] for x in pages] == [1, 2]
    assert pages[0]["char_end"] <= pages[1]["char_start"]
    assert "\x7f" not in d.content
    # soft line breaks merged: the wrapped sentence is on one line
    assert "makes for paid workspaces, the service credits" in d.content
    assert d.content_hash == sha256(d.content)


def test_pdf_cleaning():
    out = parsers._clean_pdf_text(
        "This is a long line that was wrapped by the PDF layout engine with configu-\n"
        "ration continuing here.\n\nShort heading\nNext"
    )
    assert "configuration continuing here." in out
    assert "\n\nShort heading\nNext" in out


def test_unsupported_extension():
    with pytest.raises(ValueError):
        parse_file("x.exe", b"")


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "172.16.0.1", "0.0.0.0"],
)
def test_ssrf_blocks_private_literals(ip):
    host = f"[{ip}]" if ":" in ip else ip
    with pytest.raises(UnsafeURLError):
        assert_public_url(f"http://{host}/x")


def test_ssrf_blocks_bad_scheme():
    with pytest.raises(UnsafeURLError):
        assert_public_url("file:///etc/passwd")


def test_ssrf_blocks_redirect_to_private(monkeypatch):
    def fake_gai(host, port, **kw):
        ip = "127.0.0.1" if host == "internal.test" else "93.184.216.34"
        return [(2, 1, 6, "", (ip, port))]

    monkeypatch.setattr(parsers.socket, "getaddrinfo", fake_gai)

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "public.test":
            return httpx.Response(302, headers={"location": "http://internal.test/secret"})
        return httpx.Response(200, text="secret")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(UnsafeURLError):
        parse_url("http://public.test/a", client=client)


def test_url_parse_and_size_cap(monkeypatch):
    monkeypatch.setattr(
        parsers.socket, "getaddrinfo", lambda h, p, **kw: [(2, 1, 6, "", ("93.184.216.34", p))]
    )
    html = (
        "<html><head><title>Hello Page</title></head><body><article><h1>Hello</h1>"
        + "<p>This is a reasonably long paragraph about widgets and how they work.</p>" * 5
        + "</article></body></html>"
    )
    ok = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, text=html, headers={"content-type": "text/html"})
        )
    )
    d = parse_url("http://example.test/page", client=ok)
    assert d.source_type == "url" and d.id.startswith("url/") and "widgets" in d.content
    big = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                content=b"x" * (parsers.MAX_URL_BYTES + 10),
                headers={"content-type": "text/html"},
            )
        )
    )
    with pytest.raises(ValueError, match="larger"):
        parse_url("http://example.test/big", client=big)


def test_parse_pdf_bytes_roundtrip():
    data = (DATA / "corpus/pdfs/security-whitepaper.pdf").read_bytes()
    d = parse_pdf(data, "pdf/x", title="T")
    assert d.title == "T" and d.id == "pdf/x"

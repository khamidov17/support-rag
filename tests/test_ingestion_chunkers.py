from pathlib import Path

import pytest

from support_rag.embeddings import FakeEmbedder
from support_rag.ingestion.chunkers import (
    STRATEGIES,
    chunk_document,
    heading_index,
    heading_path_at,
)
from support_rag.ingestion.parsers import parse_file, parse_markdown

DATA = Path(__file__).resolve().parents[1] / "data"

SAMPLE = (
    """---
id: billing/change-plan
title: Change plan
---
# Billing

Intro paragraph about billing.

## Change plan

Steps to change a plan. """
    + "Sentence number one about plans. " * 60
    + """

### Downgrades

Downgrading takes effect at the next renewal. """
    + "More downgrade detail here. " * 60
    + """

## Invoices

Invoices are emailed monthly.
"""
)


@pytest.fixture
def article():
    return parse_markdown(SAMPLE)


@pytest.fixture
def real_docs():
    out = []
    for p in [
        next((DATA / "corpus/articles/billing").glob("*.md")),
        next((DATA / "corpus/tickets").glob("*.json")),
        DATA / "corpus/pdfs/security-whitepaper.pdf",
    ]:
        out.append(parse_file(str(p), p.read_bytes()))
    return out


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_invariants(strategy, real_docs, article):
    for doc in [*real_docs, article]:
        chunks = chunk_document(doc, strategy, FakeEmbedder())
        assert chunks
        assert [c.ordinal for c in chunks] == list(range(len(chunks)))
        for c in chunks:
            assert c.document_id == doc.id and c.strategy == strategy
            assert doc.content[c.char_start : c.char_end] == c.text
            assert c.token_count > 0
            assert "embed_text" in c.metadata
            assert c.metadata["embed_text"].endswith(c.text.strip())
            assert doc.title in c.metadata["embed_text"]
        starts = [c.char_start for c in chunks]
        assert starts == sorted(starts)


def test_fixed_bounds(article):
    chunks = chunk_document(article, "fixed")
    assert all(c.token_count <= 400 for c in chunks)
    assert len(chunks) > 1
    assert chunks[1].char_start < chunks[0].char_end  # overlap


def test_recursive_heading_path_of_section_start():
    # a chunk that starts exactly at a section heading carries that section's path
    doc = parse_markdown(
        "# Billing\n\n"
        + "Intro sentence here. " * 90
        + "\n\n## Invoices\n\n"
        + "Invoice sentence here. " * 90,
        "inv",
    )
    paths = [c.heading_path for c in chunk_document(doc, "recursive")]
    assert paths[0] == "Billing" and "Billing > Invoices" in paths


def test_recursive_bounds_and_heading_path(article):
    chunks = chunk_document(article, "recursive")
    assert all(c.token_count <= 400 for c in chunks)
    paths = {c.heading_path for c in chunks}
    assert "Billing" in paths
    assert "Billing > Change plan > Downgrades" in paths
    # text stored without the heading prefix, embed_text carries it
    for c in chunks:
        assert not c.text.startswith("Change plan\n")
        if c.heading_path:
            assert c.heading_path in c.metadata["embed_text"]
    # correctness: path equals headings in force at the chunk's first char
    heads = heading_index(article.content)
    for c in chunks:
        lead = len(c.text) - len(c.text.lstrip())
        assert c.heading_path == heading_path_at(heads, c.char_start + lead)


def test_heading_index_ignores_code_fences():
    h = heading_index("# A\n```\n# not a heading\n```\n## B\n")
    assert [t for _, _, t in h] == ["A", "B"]


def test_semantic_bounds(real_docs):
    long = real_docs[2]  # pdf whitepaper
    chunks = chunk_document(long, "semantic", FakeEmbedder())
    assert all(c.token_count <= 500 for c in chunks)
    # all but (possibly) the last chunk respect the minimum
    assert all(c.token_count >= 100 for c in chunks[:-1])


def test_semantic_short_doc_single_chunk():
    d = parse_markdown("# Tiny\n\nJust one short note here for the test.\n", "tiny")
    assert len(chunk_document(d, "semantic", FakeEmbedder())) == 1


def test_unknown_strategy(article):
    with pytest.raises(ValueError):
        chunk_document(article, "nope")

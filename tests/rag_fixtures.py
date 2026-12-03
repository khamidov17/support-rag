"""Shared fixtures for retrieval/answer/api tests (import with `from rag_fixtures import *`)."""

import re

import pytest
from psycopg_pool import ConnectionPool

from support_rag import db, embeddings
from support_rag.config import get_settings
from support_rag.embeddings import FakeEmbedder
from support_rag.retrieval import rerank as rerank_mod
from support_rag.retrieval.dev_seed import insert_document

DOCS = {
    "account/reset-password": (
        "Reset your password",
        [
            (
                "Reset your password > Steps",
                "To reset your password open the sign in page and click Forgot password. "
                "Relay emails a reset link that expires after 60 minutes.",
            ),
            (
                "Reset your password > Troubleshooting",
                "If the reset email does not arrive check your spam folder. Contact "
                "support@relayapp.com for help.",
            ),
        ],
    ),
    "billing/change-plan": (
        "Change your subscription plan",
        [
            (
                "Change plan > Upgrade",
                "Owners can upgrade the subscription plan at Settings > Billing. "
                "Upgrades take effect immediately and are prorated.",
            ),
            ("Change plan > Downgrade", "Downgrades take effect at the end of the billing period."),
        ],
    ),
    "api/rate-limits": (
        "API rate limits",
        [
            (
                "Rate limits",
                "The API allows 100 requests per minute per token. Exceeding it returns 429.",
            )
        ],
    ),
}


class WordOverlapReranker:
    def rerank(self, query, documents, batch_size=None, **kw):
        q = set(re.findall(r"\w+", query.lower()))
        return [float(len(q & set(re.findall(r"\w+", d.lower())))) for d in documents]


@pytest.fixture
def pool(database_url):
    p = ConnectionPool(database_url, min_size=1, max_size=4, configure=db._configure, open=True)
    old, db._pool = db._pool, p
    yield p
    db._pool = old
    p.close()


@pytest.fixture
def fake_emb(monkeypatch):
    e = FakeEmbedder()
    monkeypatch.setattr(embeddings, "get_embedder", lambda: e)
    return e


@pytest.fixture
def mock_rerank(monkeypatch):
    monkeypatch.setattr(rerank_mod, "_get_model", lambda name, threads=None: WordOverlapReranker())


@pytest.fixture
def seeded(conn, pool, fake_emb, mock_rerank, monkeypatch):
    """Three documents in strategy 'fixed'. Returns {document_id: [chunk ids]}.
    Tests exercise the rerank path with the word-overlap mock; the vector floor is disabled
    because FakeEmbedder similarities are meaningless."""
    monkeypatch.setattr(get_settings(), "rerank", True)
    monkeypatch.setattr(get_settings(), "min_vector_similarity", -1.0)
    return {
        did: insert_document(did, title, chunks, fake_emb, strategy="fixed")
        for did, (title, chunks) in DOCS.items()
    }


@pytest.fixture
def threshold(monkeypatch):
    def set_(v):
        monkeypatch.setattr(get_settings(), "abstain_threshold", v)

    return set_

import os

import psycopg
import pytest
from pgvector.psycopg import register_vector

from support_rag import db
from support_rag.embeddings import FakeEmbedder
from support_rag.llm import FakeLLM

TEST_DB_URL = os.environ.get(
    "DATABASE_URL", "postgresql://support:support@localhost:5432/support_rag"
)


@pytest.fixture(scope="session")
def database_url() -> str:
    """Migrated Postgres (compose db locally, service container in CI)."""
    try:
        db.migrate(TEST_DB_URL)
    except psycopg.OperationalError as e:
        pytest.skip(f"Postgres not reachable at DATABASE_URL: {e}")
    return TEST_DB_URL


@pytest.fixture
def conn(database_url):
    """Connection with pgvector registered; all tables truncated before each test."""
    with psycopg.connect(database_url, autocommit=True) as c:
        register_vector(c)
        c.execute("TRUNCATE chunks, documents, ingest_jobs, queries RESTART IDENTITY CASCADE")
        yield c


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM("fake answer [1]")

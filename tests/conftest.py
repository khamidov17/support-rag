import os

# Point the app settings at the test database before anything imports them.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://support:support@localhost:5432/support_rag_test"
)

import psycopg  # noqa: E402
import pytest  # noqa: E402
from pgvector.psycopg import register_vector  # noqa: E402

from support_rag import db  # noqa: E402
from support_rag.embeddings import FakeEmbedder  # noqa: E402
from support_rag.llm import FakeLLM  # noqa: E402

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://support:support@localhost:5432/support_rag_test"
)


@pytest.fixture(scope="session")
def database_url() -> str:
    """Migrated Postgres (compose db locally, service container in CI).

    Tests TRUNCATE tables, so they only ever run against a database whose
    name ends in ``_test``; this protects the dev database from being wiped.
    """
    db_name = TEST_DB_URL.rsplit("/", 1)[-1].split("?", 1)[0]
    if not db_name.endswith("_test"):
        pytest.exit(f"Refusing to run tests against non-test database {db_name!r}", returncode=2)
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

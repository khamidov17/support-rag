import io
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from support_rag.api import documents
from support_rag.ingestion.parsers import parse_markdown, parse_ticket
from support_rag.ingestion.pipeline import delete_document, ingest_document

DATA = Path(__file__).resolve().parents[1] / "data"

MD = "---\nid: t/one\ntitle: One\ncategory: x\n---\n# One\n\n" + "A sentence about cats. " * 80


def counts(conn, doc_id=None):
    q = "SELECT strategy, count(*) FROM chunks GROUP BY 1"
    return dict(conn.execute(q).fetchall())


def test_ingest_idempotent(conn, database_url, fake_embedder):
    doc = parse_markdown(MD)
    first = ingest_document(doc, embedder=fake_embedder, database_url=database_url)
    assert set(first) == {"fixed", "recursive", "semantic"} and all(first.values())
    before = counts(conn)
    ids = conn.execute("SELECT id FROM chunks ORDER BY id").fetchall()
    second = ingest_document(doc, embedder=fake_embedder, database_url=database_url)
    assert second == first
    assert counts(conn) == before
    assert conn.execute("SELECT id FROM chunks ORDER BY id").fetchall() == ids  # not re-created
    assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 1


def test_changed_content_replaces_chunks(conn, database_url, fake_embedder):
    ingest_document(parse_markdown(MD), embedder=fake_embedder, database_url=database_url)
    new = parse_markdown(MD.replace("cats", "dogs"))
    ingest_document(new, ["fixed"], fake_embedder, database_url)
    texts = [r[0] for r in conn.execute("SELECT text FROM chunks")]
    assert texts and all("cats" not in t for t in texts)
    assert counts(conn) == {"fixed": len(texts)}


def test_chunk_rows(conn, database_url, fake_embedder):
    ingest_document(parse_markdown(MD), ["recursive"], fake_embedder, database_url)
    row = conn.execute(
        "SELECT heading_path, char_start, char_end, token_count, metadata, "
        "vector_dims(embedding) FROM chunks ORDER BY ordinal LIMIT 1"
    ).fetchone()
    assert row[0] == "One" and row[3] > 0 and row[5] == 384
    assert row[4]["injection_risk"] == [] or isinstance(row[4]["injection_risk"], list)
    assert "embed_text" in row[4]


def test_injection_scan_result_stored(conn, database_url, fake_embedder, monkeypatch):
    from support_rag.answer import guard

    monkeypatch.setattr(guard, "scan_injection", lambda t: ["ignore previous"])
    ingest_document(parse_markdown(MD), ["fixed"], fake_embedder, database_url)
    risks = [r[0] for r in conn.execute("SELECT metadata->'injection_risk' FROM chunks")]
    assert risks and all(r == ["ignore previous"] for r in risks)


def test_ticket_and_delete(conn, database_url, fake_embedder):
    p = next((DATA / "corpus/tickets").glob("*.json"))
    doc = parse_ticket(json.loads(p.read_text()))
    ingest_document(doc, embedder=fake_embedder, database_url=database_url)
    assert delete_document(doc.id, database_url)
    assert not delete_document(doc.id, database_url)
    assert conn.execute("SELECT count(*) FROM chunks").fetchone()[0] == 0


@pytest.fixture
def client(database_url, fake_embedder, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    app = FastAPI()
    app.include_router(documents.router, prefix="/api")
    app.dependency_overrides[documents.embedder_dep] = lambda: fake_embedder
    app.dependency_overrides[documents.database_url_dep] = lambda: database_url
    return TestClient(app)


def test_api_upload_sync_flow(client, conn):
    r = client.post(
        "/api/documents?sync=true",
        files={"file": ("one.md", io.BytesIO(MD.encode()), "text/markdown")},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["document_id"] == "t/one"
    job = client.get(f"/api/jobs/{body['job_id']}").json()
    assert job["status"] == "done" and job["error"] is None and job["finished_at"]
    docs = client.get("/api/documents").json()
    assert len(docs) == 1 and docs[0]["id"] == "t/one"
    assert set(docs[0]["chunks"]) == {"fixed", "recursive", "semantic"}
    assert docs[0]["chunk_count"] == sum(docs[0]["chunks"].values())
    assert client.delete("/api/documents/t/one").json() == {"deleted": True}
    assert client.delete("/api/documents/t/one").status_code == 404
    assert client.get("/api/documents").json() == []


def test_api_rejects(client):
    assert (
        client.post(
            "/api/documents?sync=true", files={"file": ("a.exe", io.BytesIO(b"x"), "application/x")}
        ).status_code
        == 415
    )
    big = io.BytesIO(b"x" * (documents.MAX_UPLOAD_BYTES + 1))
    assert (
        client.post(
            "/api/documents?sync=true", files={"file": ("a.md", big, "text/markdown")}
        ).status_code
        == 413
    )
    assert client.post("/api/documents", json={"url": "http://127.0.0.1/x"}).status_code == 400
    assert client.get("/api/jobs/not-a-uuid").status_code == 404


def test_api_upload_pdf_sync(client):
    p = DATA / "corpus/pdfs/service-level-agreement.pdf"
    r = client.post(
        "/api/documents?sync=true", files={"file": (p.name, p.read_bytes(), "application/pdf")}
    )
    assert r.status_code == 200 and r.json()["document_id"] == "pdf/service-level-agreement"

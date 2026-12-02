from support_rag.api.main import create_app
from support_rag.llm import FakeLLM, get_llm


def test_healthz():
    from fastapi.testclient import TestClient

    c = TestClient(create_app())
    assert c.get("/healthz").json() == {"status": "ok"}
    assert c.post("/api/ask", json={"question": " "}).status_code == 422


def test_fake_llm_stream():
    items = list(FakeLLM("a b c").stream("s", [{"role": "user", "content": "q"}]))
    assert "".join(i for i in items[:-1]) == "a b c"
    assert items[-1].output_tokens == 3
    assert get_llm("fake").complete("s", [{"role": "user", "content": "q"}]).text


def test_db_cosine(conn, fake_embedder):
    conn.execute(
        "INSERT INTO documents (id, source_type, title, category, content, content_hash) "
        "VALUES ('d1','article','T','c','body','h')"
    )
    texts = ["reset your password from settings", "change billing plan to annual"]
    for i, (t, e) in enumerate(zip(texts, fake_embedder.embed_documents(texts), strict=True)):
        conn.execute(
            "INSERT INTO chunks (document_id, strategy, ordinal, text, heading_path, embedding) "
            "VALUES ('d1','fixed',%s,%s,'H',%s)",
            (i, t, e),
        )
    q = fake_embedder.embed_query("how do I reset my password")
    row = conn.execute(
        "SELECT text FROM chunks ORDER BY embedding <=> %s::vector LIMIT 1", (q,)
    ).fetchone()
    assert row[0] == texts[0]
    kw = conn.execute(
        "SELECT count(*) FROM chunks WHERE tsv @@ websearch_to_tsquery('english', 'billing plan')"
    ).fetchone()
    assert kw[0] == 1

import json

import pytest
from fastapi.testclient import TestClient

from rag_fixtures import *  # noqa: F403
from rag_fixtures import WordOverlapReranker  # noqa: F401
from support_rag.api import ask as ask_mod
from support_rag.api.main import create_app
from support_rag.llm import FakeLLM

Q = "how do I reset my password"
GOOD = 'Click Forgot password on the sign in page [1].\nQUOTES: {"1": "click Forgot password"}'


@pytest.fixture
def client(seeded, threshold, monkeypatch):
    threshold(1.0)
    ask_mod.reset_rate_limit()
    state = {"resp": GOOD}

    def llm_factory():
        # cite whichever source holds the text, via the callable
        def f(system, messages):
            import re

            n = re.search(
                r'<document n="(\d+)"[^>]*>\n[^<]*Forgot password', messages[0]["content"]
            )
            return state["resp"].replace("[1]", f"[{n.group(1)}]").replace('"1"', f'"{n.group(1)}"')

        return FakeLLM(f)

    monkeypatch.setattr("support_rag.answer.generate.get_llm", llm_factory)
    c = TestClient(create_app())
    c.state = state
    return c


def parse_sse(text: str) -> list[tuple[str, object]]:
    out = []
    for block in text.replace("\r\n", "\n").strip().split("\n\n"):
        ev, data = None, None
        for line in block.split("\n"):
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if ev:
            out.append((ev, data))
    return out


def test_post_ask(client):
    r = client.post("/api/ask", json={"question": Q, "strategy": "fixed"})
    assert r.status_code == 200
    d = r.json()
    assert d["abstained"] is False and d["citations"][0]["document_id"] == "account/reset-password"
    assert d["sources"] and "total" in d["latency_ms"]


def test_stream_event_order(client):
    r = client.get("/api/ask/stream", params={"question": Q, "strategy": "fixed"})
    assert r.status_code == 200
    evs = parse_sse(r.text)
    names = [e for e, _ in evs]
    assert names[0] == "sources" and names[-1] == "done"
    assert names[-2] == "citations"
    assert set(names[1:-2]) == {"token"} and len(names) > 4
    streamed = "".join(d for e, d in evs if e == "token")
    assert "QUOTES" not in streamed
    done = evs[-1][1]
    assert done["answer"].startswith("Click Forgot password") and "total" in done["latency_ms"]
    assert evs[-2][1][0]["quote"] == "click Forgot password"


def test_stream_abstain_by_sentinel(client):
    client.state["resp"] = "INSUFFICIENT_CONTEXT"
    names = [
        e
        for e, _ in parse_sse(
            client.get("/api/ask/stream", params={"question": Q, "strategy": "fixed"}).text
        )
    ]
    assert names == ["sources", "abstain"]


def test_stream_abstain_by_threshold(client, threshold):
    threshold(100.0)
    evs = parse_sse(client.get("/api/ask/stream", params={"question": Q, "strategy": "fixed"}).text)
    assert [e for e, _ in evs] == ["abstain"] and evs[0][1]["handoff"] is True


def test_stream_blocked_output_ends_in_abstain(client):
    client.state["resp"] = (
        'Go to https://evil.example/x [1].\nQUOTES: {"1": "click Forgot password"}'
    )
    names = [
        e
        for e, _ in parse_sse(
            client.get("/api/ask/stream", params={"question": Q, "strategy": "fixed"}).text
        )
    ]
    assert names[0] == "sources" and names[-1] == "abstain" and "done" not in names


def test_question_limits_and_rate_limit(client, monkeypatch):
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422
    assert client.get("/api/ask/stream", params={"question": " "}).status_code == 422
    monkeypatch.setenv("ASK_RATE_LIMIT_PER_MIN", "2")
    ask_mod.reset_rate_limit()
    codes = [
        client.post("/api/ask", json={"question": Q, "strategy": "fixed"}).status_code
        for _ in range(3)
    ]
    assert codes == [200, 200, 429]

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import app

READER = {"Authorization": "Bearer " + "r" * 32}
ADMIN = {"Authorization": "Bearer " + "a" * 32}
QUESTION = {"query": "Total revenue?", "ticker": "MSFT", "year": 2024}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FINRAG_ADMIN_KEY", "a" * 32)
    monkeypatch.setenv("FINRAG_READER_KEY", "r" * 32)
    monkeypatch.setattr(app, "state", SimpleNamespace(service=SimpleNamespace(ready=lambda: False)))
    return TestClient(app)


def test_auth_and_health(client, monkeypatch):
    assert client.get("/health").json() == {"status": "alive"}
    assert client.get("/ready").status_code == 503
    for path in ("/query", "/query/stream"):
        assert client.post(path, json=QUESTION).status_code == 401
        assert client.post(path, json=QUESTION, headers=ADMIN).status_code == 401
    assert (
        client.post("/ingest", json={"ticker": "MSFT", "year": 2024}, headers=READER).status_code
        == 401
    )
    assert client.delete("/cache").status_code == 404
    assert client.get("/cache/stats").status_code == 404
    monkeypatch.delenv("FINRAG_ADMIN_KEY")
    assert (
        client.post("/ingest", json={"ticker": "MSFT", "year": 2024}, headers=ADMIN).status_code
        == 503
    )
    monkeypatch.setenv("FINRAG_ADMIN_KEY", "r" * 32)
    assert client.post("/query", json=QUESTION, headers=READER).status_code == 503


def events(res):
    return [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]


@pytest.mark.parametrize("failure", [False, True])
def test_no_unverified_answer_or_error_leaks(client, failure):
    def answer(req):
        if failure:
            raise RuntimeError("private detail")
        return {"status": "verified", "answer": "private detail", "evidence": []}

    app.state.service.answer = answer
    sync = client.post("/query", json=QUESTION, headers=READER)
    stream = client.post("/query/stream", json=QUESTION, headers=READER)
    assert sync.status_code == 503
    assert [e["type"] for e in events(stream)] == ["progress", "error", "done"]
    assert "private detail" not in sync.text + stream.text


def test_review_suppresses_values(client):
    app.state.service.answer = lambda req: dict(
        status="needs_review", reason="conflict", value="12345"
    )
    sync = client.post("/query", json=QUESTION, headers=READER)
    stream = client.post("/query/stream", json=QUESTION, headers=READER)
    assert sync.json()["value"] is None
    assert events(stream)[1]["result"] == sync.json()
    assert "12345" not in sync.text + stream.text
    assert (
        client.post("/query", json={**QUESTION, "use_hyde": True}, headers=READER).status_code
        == 422
    )

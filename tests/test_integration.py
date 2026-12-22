from types import SimpleNamespace

from local_client import LocalClient
from test_api import ADMIN, READER
from test_store import TinyEncoder

from api import app
from pipeline import FinRAG


def test_pilot_ingest_search_and_reopen(tmp_path, make_filing, monkeypatch):
    def download(ticker, year, as_of):
        assert (ticker, year) == ("MSFT", 2024)
        return make_filing("ms24", "<table><tr><td>alpha</td><td>test</td></tr></table>")

    service = FinRAG(tmp_path, ingester=SimpleNamespace(download=download), encoder=TinyEncoder())
    monkeypatch.setattr(app, "state", SimpleNamespace(service=service))
    monkeypatch.setenv("FINRAG_READER_KEY", "r" * 32)
    monkeypatch.setenv("FINRAG_ADMIN_KEY", "a" * 32)
    client = LocalClient(app)
    request = {"ticker": "msft", "year": 2024}
    assert client.get("/ready").status_code == 503
    res = client.post("/ingest", headers=ADMIN, json=request)
    assert res.status_code == 200 and res.json()["filing"]["accession"] == "0000950170-24-087843"
    app.state.service = FinRAG(tmp_path, encoder=TinyEncoder())
    assert client.get("/ready").status_code == 200
    request["query"] = "alpha"
    assert client.post("/search", json=request).status_code == 401
    output = client.post("/search", headers=READER, json=request).json()
    assert output["status"] == "search_results" and output["chunks"][0]["text"] == "alpha | test"
    assert output["revision"] == res.json()["revision"]
    assert client.post("/search", headers=READER, json={**request, "year": 2025}).status_code == 404
    assert (
        client.post("/search", headers=READER, json={**request, "as_of": "2024-01-01"}).status_code
        == 404
    )
    app.state.service.encoder.version = "new"
    assert client.post("/search", headers=READER, json=request).status_code == 409


def test_lifespan_offline(tmp_path, monkeypatch):
    import asyncio

    monkeypatch.setenv("FINRAG_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("EDGAR_IDENTITY", raising=False)
    monkeypatch.setenv("FINRAG_ADMIN_KEY", "a" * 32)

    async def exercise():
        async with app.router.lifespan_context(app):
            assert not app.state.service.ready()
            assert app.state.service.store.path.is_file()
        assert app.state.service is None

    asyncio.run(exercise())


def test_no_partial_index_published_when_vectors_invalid(tmp_path, make_filing):
    import pytest

    from finrag.filings import FilingError

    s = FinRAG(tmp_path, encoder=TinyEncoder())
    s.encoder.embed = lambda texts: [[float("nan")]] * len(texts)
    with pytest.raises(FilingError, match="invalid_embedding"):
        s.store.publish(*make_filing(), s.encoder)
    assert not s.ready()

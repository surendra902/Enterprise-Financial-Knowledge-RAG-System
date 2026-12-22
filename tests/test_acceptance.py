"""Evaluate API results by resolving the returned evidence in the original fixture."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from annual_samples import annual
from conftest import SOURCES
from local_client import LocalClient
from lxml import html
from test_api import ADMIN, READER, events
from test_store import TinyEncoder

from api import app
from pipeline import FinRAG

CONTRACT = json.loads(
    (Path(__file__).parent / "fixtures" / "acceptance.json").read_text(encoding="utf8")
)
SEC = json.loads(
    (Path(__file__).parents[1] / "verification" / "sec_evidence.json").read_text(encoding="utf8")
)["documents"]
CASES = CONTRACT["cases"]


@pytest.fixture(scope="module")
def pilot(tmp_path_factory):
    from conftest import sample

    from finrag.filings import select

    raw = {}

    def download(ticker, year, as_of):
        key = next(k for k, d in SOURCES.items() if d[0] == ticker and d[2] == year)
        row, body = sample(key, annual(key))
        raw[row["accessionNumber"]] = body
        return select(ticker, SOURCES[key][1], year, [row], lambda url: body, as_of)

    with pytest.MonkeyPatch.context() as m:
        m.setenv("FINRAG_ADMIN_KEY", "a" * 32)
        m.setenv("FINRAG_READER_KEY", "r" * 32)
        svc = FinRAG(
            tmp_path_factory.mktemp("pilot"),
            ingester=SimpleNamespace(download=download),
            encoder=None if os.getenv("FINRAG_TEST_USE_BGE") == "1" else TinyEncoder(),
        )
        m.setattr(app, "state", SimpleNamespace(service=svc))
        client = LocalClient(app)
        for ticker, _, year, *_ in SOURCES.values():
            resp = client.post("/ingest", json={"ticker": ticker, "year": year}, headers=ADMIN)
            assert resp.status_code == 200, resp.text
        records = []
        yield client, raw, records
        if os.environ.get("FINRAG_TEST_OUTPUT"):
            Path(os.environ["FINRAG_TEST_OUTPUT"]).write_text(
                json.dumps(records, indent=2), encoding="utf8"
            )


def resolve(item, raw):
    # No question ID or expected answer passed here. Check the anchor against the actual source.
    (doc_id,) = [k for k, v in CONTRACT["documents"].items() if v["accession"] == item["accession"]]
    doc = CONTRACT["documents"][doc_id]
    assert item["url"].split("#")[0] == doc["url"]
    assert item["cik"] == doc["cik"] and item["period_end"] == doc["period_end"]
    root = html.fromstring(raw[item["accession"]])
    (fact,) = root.xpath("//*[@id=$anchor]", anchor=urlsplit(item["url"]).fragment)
    assert fact.tag == "ix:nonfraction" and fact.get("contextref") == item["context_id"]
    assert fact.get("name") == item["concept"] and fact.text == item["display"]
    row = next(fact.iterancestors("tr"))
    assert item["row"].endswith(row[0].text)
    assert item["column"] == {"first_column": 2, "last_column": 2}
    assert fact in row[1].iterdescendants()
    table = next(row.iterancestors("table"))
    assert table.getprevious().text == item["statement"]
    assert fact.getroottree().getpath(fact) == item["locator"]
    matches = [
        k
        for k, f in CONTRACT["facts"].items()
        if f["document"] == doc_id
        and all(
            item[a] == f[a]
            for a in ("statement", "row", "period_type", "period_end", "unit", "value")
        )
    ]
    assert len(matches) == 1, item
    metric = matches[0].removeprefix(doc_id + "_")
    assert item["concept"] == SEC[doc_id]["facts"][metric]["concept"]
    return matches[0]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_audit_case(case, pilot):
    client, raw, records = pilot
    response = client.post("/query", headers=READER, json=case["input"])
    assert response.status_code == 200, response.text
    result = response.json()
    stream = events(client.post("/query/stream", headers=READER, json=case["input"]))
    assert [e["type"] for e in stream] == ["progress", "result", "done"]
    assert stream[1]["result"] == result
    actual = {k: v for k, v in result.items() if k not in ("answer", "metric")}
    actual["evidence"] = [resolve(e, raw) for e in result["evidence"]]
    records.append({"id": case["id"], "actual": actual})
    assert actual == case["expected"]
    if actual["status"] != "verified":
        assert "answer" not in result
    else:
        assert result["value"] in result["answer"]

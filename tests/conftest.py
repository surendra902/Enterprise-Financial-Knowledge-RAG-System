from types import SimpleNamespace

# Synthetic abbreviated iXBRL, never used as production data or read from the answer key.
import pytest
from local_client import LocalClient

from api import app
from finrag.filings import select

SOURCES = {
    "ms24": (
        "MSFT",
        "0000789019",
        2024,
        "2024-06-30",
        "2024-07-30",
        "0000950170-24-087843",
        "msft-20240630.htm",
    ),
    "ms25": (
        "MSFT",
        "0000789019",
        2025,
        "2025-06-30",
        "2025-07-30",
        "0000950170-25-100235",
        "msft-20250630.htm",
    ),
    "apple": (
        "AAPL",
        "0000320193",
        2024,
        "2024-09-28",
        "2024-11-01",
        "0000320193-24-000123",
        "aapl-20240928.htm",
    ),
    "alphabet": (
        "GOOG",
        "0001652044",
        2024,
        "2024-12-31",
        "2025-02-05",
        "0001652044-25-000014",
        "goog-20241231.htm",
    ),
}


def sample(key, content="", *, period=None):
    ticker, cik, year, end, filed, acc, doc = SOURCES[key]
    end = period or end
    row = {
        "form": "10-K",
        "reportDate": end,
        "filingDate": filed,
        "acceptanceDateTime": filed + "T15:00:00Z",
        "accessionNumber": acc,
        "primaryDocument": doc,
    }
    cover = {
        "DocumentType": "10-K",
        "EntityCentralIndexKey": cik,
        "DocumentFiscalYearFocus": year,
        "DocumentPeriodEndDate": end,
        "DocumentFiscalPeriodFocus": "FY",
        "AmendmentFlag": "false",
    }
    tags = "".join(
        f'<ix:nonNumeric name="dei:{k}" contextRef="a">{v}</ix:nonNumeric>'
        for k, v in cover.items()
    )
    body = f"<html><body><ix:header>{tags}</ix:header><h2>Item 8. Financial Statements</h2><p>{ticker} annual financial statements and disclosures.</p>{content}</body></html>".encode()
    return row, body


@pytest.fixture
def make_filing():
    def build(key="ms24", content=""):
        ticker, cik, year, *_ = SOURCES[key]
        row, data = sample(key, content)
        return select(ticker, cik, year, [row], lambda url: data)

    return build


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FINRAG_ADMIN_KEY", "a" * 32)
    monkeypatch.setenv("FINRAG_READER_KEY", "r" * 32)
    monkeypatch.setattr(app, "state", SimpleNamespace(service=SimpleNamespace(ready=lambda: False)))
    return LocalClient(app)


@pytest.fixture(autouse=True, scope="session")
def forbid_external_connections():
    import socket

    original = socket.socket.connect

    def forbid(sock, address):
        # Windows asyncio implements its internal socket pair using loopback.
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return original(sock, address)
        raise AssertionError("External connection forbidden in offline verification")

    with pytest.MonkeyPatch.context() as m:
        m.setattr(socket.socket, "connect", forbid)
        m.setenv("HF_HUB_OFFLINE", "1")
        m.setenv("TRANSFORMERS_OFFLINE", "1")
        yield

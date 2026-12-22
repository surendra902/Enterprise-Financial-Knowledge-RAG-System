from datetime import date

import httpx
import pytest
from conftest import SOURCES, sample

from finrag.filings import FilingError, SECIngester, select


@pytest.mark.parametrize("key", SOURCES)
def test_source_identity(key, make_filing):
    f, _ = make_filing(key)
    ticker, cik, fy, end, filed, acc, doc = SOURCES[key]
    assert (f.ticker, f.cik, f.fiscal_year, f.report_end, f.filed, f.accession) == (
        ticker,
        cik,
        fy,
        end,
        filed,
        acc,
    )
    assert (
        f.url == f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"
    )


@pytest.mark.parametrize("order", [["ms25", "ms24"], ["ms24", "ms25"]])
@pytest.mark.parametrize("year", [2024, 2025])
def test_exact_year(order, year):
    rows = [sample(k)[0] for k in order]
    bodies = {sample(k)[0]["primaryDocument"]: sample(k)[1] for k in order}
    f, _ = select("msft", "789019", year, rows, lambda u: bodies[u.rsplit("/", 1)[1]])
    assert f.accession == SOURCES["ms" + str(year)[-2:]][5]


def test_no_latest_no_amendment_no_lookahead():
    r, body = sample("ms25")
    for y, rows, cutoff in [
        (2010, [r], None),
        (2025, [dict(r, form="10-K/A")], None),
        (2025, [r], date(2025, 7, 1)),
    ]:
        with pytest.raises(FilingError, match="missing_filing|filing_unavailable_as_of"):
            select(
                "MSFT",
                "789019",
                y,
                rows,
                lambda url: pytest.fail("downloaded wrong source"),
                cutoff,
            )
    f, _ = select(
        "MSFT", "789019", 2025, [r, dict(r, form="10-K/A")], lambda url: body, date(2025, 7, 30)
    )
    assert f.form == "10-K"


def test_short_year_boundary():
    r, body = sample("ms24", period="2025-01-03")
    r.update(filingDate="2025-02-07", acceptanceDateTime="2025-02-07T12:00:00Z")
    f, _ = select("MSFT", "789019", 2024, [r], lambda u: body)
    assert f.fiscal_year == 2024
    with pytest.raises(FilingError, match="missing_filing"):
        select("MSFT", "789019", 2025, [r], lambda u: body)


@pytest.mark.parametrize(
    "old,new",
    [
        (b"0000789019", b"0000320193"),
        (b"2024-06-30", b"2023-06-30"),
        (b"DocumentFiscalYearFocus", b"x"),
        (b">FY<", b">Q1<"),
        (b">false<", b">true<"),
        (b">10-K<", b">10-K/A<"),
    ],
)
def test_mismatched_cover(old, new):
    row, body = sample("ms24")
    with pytest.raises(FilingError):
        select("MSFT", "789019", 2024, [row], lambda url: body.replace(old, new))


def test_conflicting_originals():
    r, body = sample("ms24")
    with pytest.raises(FilingError, match="conflicting_originals"):
        select(
            "MSFT",
            "789019",
            2024,
            [r, dict(r, accessionNumber="0000950170-24-087844")],
            lambda u: body,
        )


def test_offline_submissions_and_history(monkeypatch):
    monkeypatch.delenv("EDGAR_IDENTITY", raising=False)
    with pytest.raises(FilingError, match="identity"):
        SECIngester().download("MSFT", 2024)
    row, body = sample("ms24")

    def mock(request):
        path = request.url.path
        assert request.headers["user-agent"] == "Test test@example.org"
        if path.endswith("company_tickers.json"):
            return httpx.Response(200, json={"0": {"cik_str": 789019, "ticker": "MSFT"}})
        if path.endswith("CIK0000789019.json"):
            return httpx.Response(
                200,
                json={
                    "cik": "0000789019",
                    "filings": {
                        "recent": {"form": []},
                        "files": [
                            {
                                "filingFrom": "2024-01-01",
                                "filingTo": "2024-12-31",
                                "name": "CIK0000789019-submissions-001.json",
                            }
                        ],
                    },
                },
            )
        if path.endswith("-001.json"):
            return httpx.Response(200, json={k: [v] for k, v in row.items()})
        assert path == "/Archives/edgar/data/789019/000095017024087843/msft-20240630.htm"
        return httpx.Response(200, content=body)

    f, raw = SECIngester("Test test@example.org", httpx.MockTransport(mock)).download("msft", 2024)
    assert raw == body and f.accession == "0000950170-24-087843"

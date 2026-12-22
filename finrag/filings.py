"""Select the original annual filing by the report and verified DEI cover facts."""

from __future__ import annotations

import hashlib
import os
import re
import threading
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Callable

import httpx
from lxml import html


class FilingError(ValueError):
    """Expected refusal, with a stable reason suitable for API clients."""


@dataclass(frozen=True)
class Filing:
    ticker: str
    cik: str
    fiscal_year: int
    report_end: str
    filed: str
    accepted: str
    accession: str
    primary_document: str
    sha256: str
    form: str = "10-K"

    @property
    def url(self):
        return f"https://www.sec.gov/Archives/edgar/data/{int(self.cik)}/{self.accession.replace('-', '')}/{self.primary_document}"

    def available(self, cutoff: date | None):
        # Date-only queries use the end of the specified day, never the report date.
        return cutoff is None or max(self.filed, self.accepted[:10]) <= cutoff.isoformat()

    def metadata(self):
        return {**asdict(self), "url": self.url}


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def tree(body: bytes):
    if not body or len(body) > 50_000_000:
        raise FilingError("invalid_primary_document")
    try:
        return html.fromstring(body, parser=html.HTMLParser(no_network=True, encoding="utf-8"))
    except (ValueError, html.etree.ParserError) as exc:
        raise FilingError("invalid_primary_document") from exc


def text(el):
    return " ".join("".join(el.itertext()).split())


def hidden(node):
    for el in (node, *node.iterancestors()):
        if el.tag in {"ix:header", "ix:hidden", "script", "style", "noscript", "template"}:
            return True
        style = re.sub(r"\s+", "", el.get("style", "").lower())
        if el.get("hidden") is not None or "display:none" in style or "visibility:hidden" in style:
            return True
    return False


def locator(node):
    # lxml's HTML parser preserves the colon in tag names without binding an XML prefix.
    path = node.getroottree().getpath(node)
    return re.sub(r"/([\w.-]+:[\w.-]+)", r"/*[name()='\1']", path)


def cover(body: bytes):
    values = {}
    for el in tree(body).iter():
        if el.tag != "ix:nonnumeric":
            continue
        key = el.get("name", "").lower()
        if key.startswith("dei:"):
            values.setdefault(key[4:], set()).add(text(el))

    def one(key):
        vs = values.get(key, set())
        if len(vs) != 1:
            raise FilingError("missing_or_conflicting_cover")
        return next(iter(vs))

    if one("documenttype") != "10-K" or one("documentfiscalperiodfocus") != "FY":
        raise FilingError("not_original_annual")
    if "amendmentflag" in values and one("amendmentflag").lower() not in {"false", "0"}:
        raise FilingError("amendment")
    raw = one("documentperiodenddate").replace(" ,", ",")
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%m/%d/%Y", "%B %d %Y"):
        try:
            period = datetime.strptime(raw, fmt).date()
            break
        except ValueError:
            continue
    else:
        raise FilingError("invalid_period_end")
    fy = one("documentfiscalyearfocus")
    cik = one("entitycentralindexkey")
    if not re.fullmatch(r"\d{4}", fy) or not re.fullmatch(r"\d{1,10}", cik):
        raise FilingError("invalid_cover")
    return cik.zfill(10), int(fy), period


def validate(filing: Filing, body: bytes):
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", filing.ticker):
        raise FilingError("invalid_ticker")
    if filing.form != "10-K" or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", filing.accession):
        raise FilingError("invalid_accession")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*\.html?", filing.primary_document, re.I):
        raise FilingError("invalid_primary_document")
    if filing.sha256 != digest(body):
        raise FilingError("source_digest_mismatch")
    cik, fy, period = cover(body)
    if (cik, fy, period.isoformat()) != (filing.cik, filing.fiscal_year, filing.report_end):
        raise FilingError("cover_mismatch")
    try:
        filed = date.fromisoformat(filing.filed)
        accepted = datetime.fromisoformat(filing.accepted).date()
    except ValueError as exc:
        raise FilingError("invalid_filing_date") from exc
    if min(filed, accepted) < period or abs(fy - period.year) > 1:
        raise FilingError("invalid_filing_date")


def select(
    ticker: str,
    cik: str,
    year: int,
    rows: list[dict],
    fetch: Callable[[str], bytes],
    as_of: date | None = None,
):
    """Use submissions only to shortlist. A fiscal year can end early next January."""
    matches = {}
    too_late = False
    for row in rows:
        if row["form"] != "10-K":
            continue
        end = date.fromisoformat(row["reportDate"])
        if end.year != year and not (end.year == year + 1 and end.month == 1):
            continue
        doc = row["primaryDocument"]
        accession = row["accessionNumber"]
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) or not re.fullmatch(
            r"[A-Za-z0-9][\w.-]*\.html?", doc, re.I
        ):
            raise FilingError("invalid_primary_document")
        candidate = Filing(
            ticker.upper(),
            cik.zfill(10),
            year,
            end.isoformat(),
            row["filingDate"],
            row["acceptanceDateTime"],
            accession,
            doc,
            "",
        )
        if not candidate.available(as_of):
            too_late = True
            continue
        body = fetch(candidate.url)
        found_cik, found_fy, found_end = cover(body)
        if found_cik != candidate.cik or found_end != end:
            raise FilingError("cover_mismatch")
        if found_fy != year:
            continue
        filing = Filing(**{**asdict(candidate), "sha256": digest(body)})
        validate(filing, body)
        if accession in matches and matches[accession][0] != filing:
            raise FilingError("conflicting_originals")
        matches[accession] = (filing, body)
    if not matches:
        raise FilingError("filing_unavailable_as_of" if too_late else "missing_filing")
    if len(matches) != 1:
        raise FilingError("conflicting_originals")
    return next(iter(matches.values()))


class SECIngester:
    """Single-process EDGAR transport. Tests inject a local MockTransport."""

    _lock = threading.Lock()
    _next = 0.0

    def __init__(self, identity=None, transport=None):
        self.identity = identity or os.environ.get("EDGAR_IDENTITY", "")
        self.transport = transport

    def download(self, ticker: str, year: int, as_of: date | None = None):
        if not re.fullmatch(r".+\s+[^@\s]+@[^@\s]+\.[^@\s]+", self.identity):
            raise FilingError("edgar_identity_required")
        with httpx.Client(
            headers={"User-Agent": self.identity}, timeout=30, transport=self.transport
        ) as client:

            def get(url):
                for attempt in range(3):
                    with SECIngester._lock:
                        time.sleep(max(0, SECIngester._next - time.monotonic()))
                        SECIngester._next = time.monotonic() + 0.21
                    resp = client.get(url)
                    if resp.status_code not in (429, 502, 503, 504) or attempt == 2:
                        return resp.raise_for_status()
                    retry = resp.headers.get("Retry-After", "")
                    if retry and (not retry.isdigit() or int(retry) > 30):
                        resp.raise_for_status()
                    time.sleep(max(2**attempt, int(retry or 0)))

            issuers = get("https://www.sec.gov/files/company_tickers.json").json()
            ciks = {
                str(d["cik_str"]).zfill(10)
                for d in issuers.values()
                if d["ticker"].upper() == ticker.upper()
            }
            if len(ciks) != 1:
                raise FilingError("unresolved_issuer")
            cik = ciks.pop()
            base = "https://data.sec.gov/submissions/"
            sub = get(f"{base}CIK{cik}.json").json()
            if str(sub["cik"]).zfill(10) != cik:
                raise FilingError("issuer_mismatch")
            tables = [sub["filings"]["recent"]]
            for page in sub["filings"].get("files", []):
                if int(page["filingFrom"][:4]) <= year + 2 and int(page["filingTo"][:4]) >= year:
                    if not re.fullmatch(r"CIK\d{10}-submissions-\d+\.json", page["name"]):
                        raise FilingError("invalid_history_page")
                    tables.append(get(base + page["name"]).json())
            rows = []
            for cols in tables:
                for i, form in enumerate(cols["form"]):
                    if form == "10-K":
                        rows.append(
                            {
                                k: cols[k][i]
                                for k in (
                                    "accessionNumber",
                                    "form",
                                    "reportDate",
                                    "filingDate",
                                    "acceptanceDateTime",
                                    "primaryDocument",
                                )
                            }
                        )
            return select(ticker, cik, year, rows, lambda url: get(url).content, as_of)

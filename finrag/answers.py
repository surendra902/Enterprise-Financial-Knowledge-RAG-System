"""Resolve a limited metric language. Unrecognized questions are never sent to a generator."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from .facts import Facts
from .filings import FilingError

NAMES = {
    "microsoft": "MSFT",
    "apple": "AAPL",
    "alphabet": "GOOG",
    "google": "GOOG",
    "msft": "MSFT",
    "aapl": "AAPL",
    "goog": "GOOG",
    "googl": "GOOGL",
}
ALIASES = {
    "revenue": r"(?:total |consolidated |net )?(?:revenue|revenues|net sales)",
    "cost_of_revenue": r"(?:total )?cost of (?:revenue|sales)",
    "operating_income": r"operating income|income from operations",
    "net_income": r"net (?:income|earnings)",
    "eps_basic": r"basic (?:earnings per share|eps)",
    "eps_diluted": r"diluted (?:earnings per share|eps)",
    "assets": r"total assets(?: at year-end)?",
    "cfo": r"(?:net )?cash from operations|operating cash flow",
    "ppe": r"(?:cash flow )?additions to property and equipment(?: with reported sign)?",
    "revenue_growth": r"(?:total )?revenue (?:growth|grow)(?: rate)?(?: from to)?|(?:year-over-year |yoy )?growth (?:total )?revenue",
    "cash_after_capex": r"(?:operating cash flow|cash from operations) (?:less|minus) (?:absolute value of cash spent on additions to property and equipment|capex)",
}


def decline(status, reason):
    return {
        "status": status,
        "reason": reason,
        "value": None,
        "unit": None,
        "calculation": None,
        "evidence": [],
    }


def resolve(req):
    q = req.query.casefold().replace("’", "'").rstrip(" .?")
    if not req.ticker:
        return decline("clarify", "missing_issuer")
    ticker = req.ticker.upper()
    for name, code in NAMES.items():
        if re.search(rf"\b{name}\b", q) and ticker != code:
            return decline("clarify", "issuer_conflict")
    years = req.fiscal_years or ([req.year] if req.year else [])
    if not years:
        return decline("clarify", "missing_period")
    if len(years) == 2 and years[0] >= years[1]:
        return decline("clarify", "period_order")
    if "as of" in q:
        q, _, cutoff = q.partition("as of")
        for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y"):
            try:
                day = datetime.strptime(cutoff.strip(), fmt).date()
                break
            except ValueError:
                continue
        else:
            return decline("clarify", "invalid_cutoff")
        if day != req.as_of:
            return decline("clarify", "cutoff_conflict")
    stated = [int(v) for v in re.findall(r"\b(?:fy\s*)?(20\d\d|2100)\b", q)]
    if stated and stated != years:
        return decline("clarify", "period_conflict")
    q = re.sub(r"\b(?:fy\s*)?(?:20\d\d|2100)\b", " ", q)
    q = re.sub(r"\b(" + "|".join(map(re.escape, [*NAMES, ticker.lower()])) + r")\b(?:'s)?", " ", q)
    q = re.sub(r"^from (?:its |the )?10-k,?\s*", "", q)
    q = re.sub(r"\bin (?:the )?(?:supplied |original )?filings?$", "", q)
    # Only supported qualifiers may be discarded. Reject different bases or precision.
    q = re.sub(
        r"[?.]\s*use (?:each |the )?original filings?(?: and round (?:the )?percent to (?:two|2) decimals?)?$",
        "",
        q,
    )
    q = re.sub(r"\b(what|how much|was|were|did|for|compute|the|in|is|are)\b", " ", q)
    q = " ".join(q.replace(",", " ").split())
    if q in ("eps", "earnings per share"):
        return decline("clarify", "basic_or_diluted")
    metric = next((m for m, p in ALIASES.items() if re.fullmatch(p, q)), None)
    if not metric:
        return decline("abstain", "unsupported_question")
    if len(years) != (2 if metric == "revenue_growth" else 1):
        return decline("clarify", "period_count")
    return ticker, years, metric


def calculate(metric, docs):
    if metric == "revenue_growth":
        older, newer = docs
        evidence = [newer.get("revenue"), older.get("revenue")]
        a, b = [Decimal(x["value"]) for x in evidence]
        if b <= 0:
            return decline("needs_review", "invalid_baseline")
        number = (100 * (a - b) / b).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        value, unit, formula = str(number), "percent", "100 * (first - second) / second"
    elif metric == "cash_after_capex":
        evidence = [docs[0].get("cfo"), docs[0].get("ppe")]
        if evidence[0]["period_start"] != evidence[1]["period_start"]:
            return decline("needs_review", "incompatible_periods")
        a, b = [Decimal(x["value"]) for x in evidence]
        value, unit, formula = format(a - abs(b), "f"), "USD millions", "first - abs(second)"
    else:
        evidence = [docs[0].get(metric)]
        value, unit, formula = evidence[0]["value"], evidence[0]["unit"], "reported"
    if len(evidence) > 1 and any(x["unit"] != "USD millions" for x in evidence):
        return decline("needs_review", "incompatible_units")
    name = {
        "ppe": "cash flow for additions to property and equipment",
        "cfo": "net cash from operations",
        "eps_diluted": "diluted EPS",
        "eps_basic": "basic EPS",
        "assets": "total assets",
        "cash_after_capex": "operating cash flow less capital expenditures",
    }.get(metric, metric.replace("_", " "))
    periods = " to ".join(f"FY{doc.snap.filing.fiscal_year}" for doc in docs)
    refs = " ".join(f"[{i + 1}]" for i in range(len(evidence)))
    answer = f"{evidence[0]['ticker']} {periods} {name} = {value} {unit} {refs}"
    return {
        "status": "verified",
        "metric": metric,
        "value": value,
        "unit": unit,
        "calculation": formula,
        "evidence": evidence,
        "answer": answer,
    }


def answer(req, store):
    parsed = resolve(req)
    if isinstance(parsed, dict):
        return parsed
    ticker, years, metric = parsed
    try:
        snapshots = store.read(ticker, years, req.as_of)
        return calculate(metric, [Facts(s) for s in snapshots])
    except FilingError as exc:
        reason = str(exc)
        if reason in {"missing_filing", "filing_unavailable_as_of", "missing_evidence"}:
            return decline("abstain", reason)
        return decline("needs_review", reason)

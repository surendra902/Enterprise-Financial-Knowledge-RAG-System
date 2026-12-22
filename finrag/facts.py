"""Conservative subset of inline XBRL for consolidated, annual USD statements."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date
from decimal import Decimal

from .filings import FilingError, text, tree
from .store import Snapshot

# Each permitted concept also requires a compatible, visible financial statement row.
CONCEPTS = {
    "revenue": (
        {"RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"},
        r"(?:total |net )?revenues?|(?:total )?net sales",
    ),
    "cost_of_revenue": (
        {"CostOfRevenue", "CostOfGoodsAndServicesSold"},
        r"(?:total )?cost of (?:revenues?|sales)",
    ),
    "operating_income": ({"OperatingIncomeLoss"}, r"operating income|income from operations"),
    "net_income": ({"NetIncomeLoss", "ProfitLoss"}, r"net income|net earnings"),
    "eps_basic": (
        {"EarningsPerShareBasic"},
        r"basic(?: earnings per share)?|earnings per share.basic",
    ),
    "eps_diluted": (
        {"EarningsPerShareDiluted"},
        r"diluted(?: earnings per share)?|earnings per share.diluted",
    ),
    "assets": ({"Assets"}, r"total assets"),
    "cfo": (
        {"NetCashProvidedByUsedInOperatingActivities"},
        r"net cash (?:from operations|provided by operating activities)",
    ),
    "ppe": (
        {"PaymentsToAcquirePropertyPlantAndEquipment"},
        r"(?:additions to|purchases of) property(?:, plant,? and| and) equipment",
    ),
}
STATEMENTS = {
    "income": {
        "income statements",
        "statements of income",
        "consolidated statements of income",
        "consolidated statements of operations",
        "consolidated income statements",
    },
    "balance": {"balance sheets", "consolidated balance sheets"},
    "cash": {
        "cash flows statements",
        "statements of cash flows",
        "consolidated statements of cash flows",
        "cash flow statements",
    },
}


def statement_name(table, metric):
    kind = "balance" if metric == "assets" else "cash" if metric in ("ppe", "cfo") else "income"
    # Only accept a recognizable heading adjacent to this table, never a different statement.
    for prefix in [table, *list(table.iterancestors())[:2]]:
        for i, sibling in enumerate(prefix.itersiblings(preceding=True)):
            if i >= 6 or sibling.tag == "table":
                break
            name = text(sibling).strip().rstrip(":")
            if name.lower() in STATEMENTS[kind]:
                return name
            if any(name.lower() in terms for terms in STATEMENTS.values()):
                return None
    return None


def context_period(context, filing, instant):
    if any(
        True
        for _ in context.iter(
            "xbrli:segment", "xbrli:scenario", "xbrldi:explicitmember", "xbrldi:typedmember"
        )
    ):
        return None
    ids = [text(el).zfill(10) for el in context.iter("xbrli:identifier")]
    if ids != [filing.cik]:
        return None
    periods = [text(el) for el in context.iter("xbrli:instant" if instant else "xbrli:enddate")]
    if periods != [filing.report_end]:
        return None
    if instant:
        return {"period_type": "instant", "period_start": None}
    starts = [text(el) for el in context.iter("xbrli:startdate")]
    if len(starts) != 1:
        return None
    try:
        days = (date.fromisoformat(filing.report_end) - date.fromisoformat(starts[0])).days + 1
    except ValueError:
        return None
    if not 350 <= days <= 380:
        return None
    return {"period_type": "annual", "period_start": starts[0]}


def unit_ok(unit, per_share):
    if unit is None or unit.tag != "xbrli:unit":
        return False
    if not per_share:
        return len(unit) == 1 and unit[0].tag == "xbrli:measure" and text(unit[0]) == "iso4217:USD"
    if len(unit) != 1 or unit[0].tag != "xbrli:divide" or len(unit[0]) != 2:
        return False
    num, den = unit[0]
    return (
        num.tag == "xbrli:unitnumerator"
        and den.tag == "xbrli:unitdenominator"
        and len(num) == len(den) == 1
        and num[0].tag == den[0].tag == "xbrli:measure"
        and text(num[0]) == "iso4217:USD"
        and text(den[0]) == "xbrli:shares"
    )


def verify_column(table, row, node, metric, filing):
    """Refuse conflicting visible scales and period headers. Context and units remain mandatory."""

    def positions(tr):
        left = 0
        for cell in tr.iterchildren("td", "th"):
            width = cell.get("colspan", "1")
            if not re.fullmatch(r"[1-9]\d{0,2}", width):
                raise FilingError("ambiguous_columns")
            yield left, left + int(width), cell
            left += int(width)

    target = next(node.iterancestors("td", "th"), None)
    span = next(((a, b) for a, b, c in positions(row) if c is target), None)
    if not span:
        raise FilingError("unresolved_column")
    declared = set()
    years = set()
    for prior in table.iter("tr"):
        if prior is row:
            break
        if next(prior.iterancestors("table"), None) is not table:
            continue
        if next(prior.iter("ix:nonfraction"), None) is not None:
            continue
        declared.update(re.findall(r"\bin (thousands|millions|billions)\b", text(prior).lower()))
        for a, b, cell in positions(prior):
            if a < span[1] and b > span[0]:
                years.update(re.findall(r"\b(?:19|20)\d{2}\b", text(cell)))
    if years and (
        len(years) != 1 or not years.issubset({str(filing.fiscal_year), filing.report_end[:4]})
    ):
        raise FilingError("column_period_conflict")
    if not metric.startswith("eps_") and declared:
        powers = {"thousands": "3", "millions": "6", "billions": "9"}
        if len(declared) != 1 or node.get("scale", "0") != powers[declared.pop()]:
            raise FilingError("scale_conflict")
    return {"first_column": span[0] + 1, "last_column": span[1]}


def amount(node, metric):
    value = text(node)
    scale = node.get("scale", "0")
    fmt = node.get("format", "").split(":")[-1]
    if (
        fmt not in {"", "num-dot-decimal", "numdotdecimal"}
        or node.get("sign", "") not in {"", "-"}
        or node.get("xsi:nil") in {"true", "1"}
        or not re.fullmatch(r"-?[0-9]", scale)
        or not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", value)
        or len(value) > 24
        or node.get("continuedat")
        or any(True for _ in node.iterdescendants("ix:exclude"))
    ):
        raise FilingError("unsupported_number")
    eps = metric.startswith("eps_")
    if eps and int(scale) != 0:
        raise FilingError("invalid_per_share_scale")
    raw = Decimal(value.replace(",", ""))
    n = raw.scaleb(int(scale) - (0 if eps else 6))
    if node.get("sign") == "-":
        n = -n
    if metric == "ppe":
        # PaymentsToAcquire... is normally tagged as a positive payment.
        # Normalize the outflow to its cash-flow statement sign, once.
        n = -abs(n)
    if eps:
        if n != n.quantize(Decimal("0.01")):
            raise FilingError("unsupported_precision")
        return f"{n:.2f}", "USD/share"
    return format(n.normalize(), "f"), "USD millions"


class Facts:
    def __init__(self, snap: Snapshot):
        self.snap = snap
        self.root = tree(snap.source)
        tagged = [el for el in self.root.iter() if el.get("id")]
        counts = Counter(el.get("id") for el in tagged)
        self.ids = {el.get("id"): el for el in tagged if counts[el.get("id")] == 1}

    def get(self, metric):
        concepts, row_pattern = CONCEPTS[metric]
        filing = self.snap.filing
        matches = []
        for node in self.root.iter("ix:nonfraction"):
            concept = node.get("name", "")
            if not concept.startswith("us-gaap:") or concept.split(":")[-1] not in concepts:
                continue
            context = self.ids.get(node.get("contextref"))
            if context is None or context.tag != "xbrli:context":
                continue
            period = context_period(context, filing, metric == "assets")
            if not period:
                continue
            row = next(node.iterancestors("tr"), None)
            table = next(node.iterancestors("table"), None)
            if row is None or table is None:
                continue
            statement = statement_name(table, metric)
            if not statement:
                continue
            if any(
                a.tag in ("ix:header", "ix:hidden", "script", "style")
                or "display:none" in a.get("style", "").lower().replace(" ", "")
                for a in [node, *node.iterancestors()]
            ):
                continue
            label = next((text(c).rstrip(":") for c in row.iterchildren("th", "td") if text(c)), "")
            if not re.fullmatch(row_pattern, label, re.I):
                continue
            if metric.startswith("eps_") and label.lower() in {"basic", "diluted"}:
                label = "Earnings per share / " + label
            if not unit_ok(self.ids.get(node.get("unitref")), metric.startswith("eps_")):
                raise FilingError("unit_conflict")
            column = verify_column(table, row, node, metric, filing)
            value, unit = amount(node, metric)
            anchor = node.get("id", "")
            if not re.fullmatch(r"[\w.:-]+", anchor) or self.ids.get(anchor) is not node:
                raise FilingError("unresolved_anchor")
            matches.append(
                {
                    "metric": metric,
                    "column": column,
                    "statement": statement,
                    "row": label,
                    "value": value,
                    "unit": unit,
                    "display": text(node),
                    "scale": int(node.get("scale", "0")),
                    "sign": node.get("sign", ""),
                    "concept": concept,
                    "context_id": context.get("id"),
                    "period_end": filing.report_end,
                    **period,
                    "ticker": filing.ticker,
                    "cik": filing.cik,
                    "fiscal_year": filing.fiscal_year,
                    "accession": filing.accession,
                    "filed": filing.filed,
                    "url": filing.url + "#" + anchor,
                    "locator": node.getroottree().getpath(node),
                    "revision": self.snap.revision,
                    "document_sha256": filing.sha256,
                }
            )
        if not matches:
            raise FilingError("missing_evidence")
        if len({(m["value"], m["unit"], m["period_start"]) for m in matches}) != 1:
            raise FilingError("conflicting_facts")
        return matches[0]

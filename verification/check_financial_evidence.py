"""Recheck the saved SEC observations against the contract and API replay, entirely offline."""

import csv
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
MILLIONS = "USD millions"
MS_METRICS = {
    "revenue",
    "cost_of_revenue",
    "operating_income",
    "net_income",
    "eps_basic",
    "eps_diluted",
    "assets",
    "cfo",
    "ppe",
}
# Original printed pages and SEC statement numbers, in income, balance, cash flow order.
PAGES = {
    "M24": {"R2": 56, "R4": 58, "R6": 59},
    "M25": {"R2": 50, "R4": 52, "R6": 53},
    "A24": {"R3": 29},
    "G24": {"R5": 53},
}


def equal(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: got {actual!r}, expected {expected!r}")


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate ID or key {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def amount(display):
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})*(?:\.\d{2})?|\(\d{1,3}(?:,\d{3})*\))", display):
        raise ValueError(f"malformed statement amount {display!r}")
    return Decimal(display.replace(",", "").replace("(", "-").replace(")", ""))


def cents(number):
    return number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def reconcile(doc_id, a):
    """Rebuild the target values from other lines of the original statements."""
    if not all(type(value) is int for value in a.values()):
        raise ValueError(f"{doc_id} auxiliary units must be whole millions")
    if doc_id == "A24":
        revenue = a["products"] + a["services"]
        equal(revenue, a["gross_margin"] + a["cost_of_sales"], "Apple gross margin")
        return {"revenue": revenue}
    if doc_id == "G24":
        revenue = a["services"] + a["cloud"] + a["other_bets"] + a["hedging"]
        equal(revenue, a["note_2_total"], "Alphabet Note 2")
        equal(revenue, a["expenses"] + a["operating_income"], "Alphabet operating income")
        return {"revenue": revenue}

    revenue = a["product_sales"] + a["services_and_other_sales"]
    cost = a["product_cost"] + a["services_and_other_cost"]
    equal(revenue - cost, a["gross_margin"], f"{doc_id} gross margin")
    operating = a["gross_margin"] - a["research"] - a["marketing"] - a["general"]
    equal(operating + a["other_income_net"], a["pretax"], f"{doc_id} pretax")
    net = a["pretax"] - a["tax"]
    equal(a["cash_end"] - a["cash_start"], a["cash_change"], f"{doc_id} cash change")
    other_investing = sum(
        a[k] for k in ("acquisitions", "purchases", "maturities", "sales", "investing_other")
    )
    return {
        "revenue": revenue,
        "cost_of_revenue": cost,
        "operating_income": operating,
        "net_income": net,
        "eps_basic": cents(Decimal(net) / a["basic_shares"]),
        "eps_diluted": cents(Decimal(net) / a["diluted_shares"]),
        "assets": a["liabilities"] + a["equity"],
        "cfo": a["cash_change"] - a["financing"] - a["investing"] - a["fx"],
        "ppe": a["investing"] - other_investing,
    }


def check_document(key, doc, contract):
    fields = ("issuer", "cik", "fy", "period_end", "filed", "accession", "url", "filing_detail")
    equal({k: doc[k] for k in fields}, contract, f"{key} filing identity")
    equal((doc["form"], doc["focus"], doc["amended"]), ("10-K", "FY", False), key)
    equal((doc["primary_column"], doc["rendered_column"]), (3 if key == "G24" else 1, 1), key)
    base = f"https://www.sec.gov/Archives/edgar/data/{int(doc['cik'])}/{doc['accession'].replace('-', '')}/"
    equal(doc["cover"], base + "R1.htm", f"{key} cover")
    equal(doc["filing_detail"], base + doc["accession"] + "-index.htm", f"{key} index")
    equal({k: r["page"] for k, r in doc["reports"].items()}, PAGES[key], f"{key} pages")
    for name, report in doc["reports"].items():
        equal(report["rendered"], base + name + ".htm", f"{key} rendering")
    equal(set(doc["facts"]), MS_METRICS if key.startswith("M") else {"revenue"}, f"{key} scope")


def verify(sec, contract, responses):
    docs = sec["documents"]
    equal(set(docs), set(PAGES), "filings")
    equal(set(contract["documents"]), set(PAGES), "contract filings")
    cases = unique((case["id"], case) for case in contract["cases"])
    actual = unique((r["id"], r["actual"]) for r in responses)
    equal(set(actual), set(cases), "response IDs")
    values, rows = {}, {}
    expected = {}
    for key, doc in docs.items():
        check_document(key, doc, contract["documents"][key])
        tied = reconcile(key, doc["auxiliary"])
        for metric, cell in doc["facts"].items():
            fid = f"{key}_{metric}"
            report = doc["reports"][cell["report"]]
            unit = "USD/share" if metric.startswith("eps_") else MILLIONS
            period = "instant" if metric == "assets" else "annual"
            equal((cell["unit"], cell["period_type"]), (unit, period), fid)
            value = amount(cell["printed"])
            equal(cell["rendered"], cell["printed"], f"{fid} SEC rendering")
            equal(str(tied[metric]), str(value), f"{fid} accounting reconciliation")
            equal(value < 0, metric == "ppe", f"{fid} cash sign")
            fact = dict(
                document=key,
                statement=report["statement"],
                row=cell["row"],
                period_end=doc["period_end"],
                period_type=period,
                value=str(value),
                unit=unit,
            )
            equal(contract["facts"][fid], fact, fid)
            query = cases[fid]["input"]
            equal((query["ticker"], query["fiscal_year"]), (doc["issuer"], doc["fy"]), fid)
            values[fid] = value
            expected[fid] = (str(value), unit, [fid], "reported")
            rows[fid] = {
                "ID": fid,
                "Ticker": doc["issuer"],
                "CIK": doc["cik"],
                "Accession": doc["accession"],
                "Period end": doc["period_end"],
                "SEC filing": doc["url"],
                "Statement": report["statement"],
                "Row": cell["row"],
                "Fixture value": fact["value"],
                "Unit": unit,
                "Page": str(report["page"]),
                "Period type": period,
                "As printed": cell["printed"],
                "SEC rendering": report["rendered"],
                "Rendered row": cell["rendered_row"],
                "Rendered amount": cell["rendered"],
                "Concept": cell["concept"],
                "Recomputed": str(tied[metric]),
                "Original cell confirmed": "Yes (automated)",
                "Review method": "Automated SEC reconciliation",
                "Review date": sec["review_date"],
            }

    equal(set(values), set(contract["facts"]), "fact IDs")
    equal(
        docs["M25"]["prior_column_check"],
        {k: c["printed"] for k, c in docs["M24"]["facts"].items()},
        "Microsoft comparative column",
    )
    yoy, fcf = cases["YOY"]["input"], cases["FCF"]["input"]
    equal((yoy["ticker"], yoy["fiscal_years"]), ("MSFT", [2024, 2025]), "YOY scope")
    equal((fcf["ticker"], fcf["fiscal_year"]), ("MSFT", 2025), "FCF scope")
    old, new = values["M24_revenue"], values["M25_revenue"]
    growth = cents(100 * (new - old) / old)
    cash = values["M25_cfo"] - abs(values["M25_ppe"])
    expected["YOY"] = (
        str(growth),
        "percent",
        ["M25_revenue", "M24_revenue"],
        "100 * (first - second) / second",
    )
    expected["FCF"] = (str(cash), MILLIONS, ["M25_cfo", "M25_ppe"], "first - abs(second)")
    equal(
        {k for k, v in actual.items() if v["status"] == "verified"},
        set(expected),
        "numeric outputs",
    )
    for fid, (value, unit, refs, formula) in expected.items():
        answer = dict(status="verified", value=value, unit=unit, evidence=refs, calculation=formula)
        equal(cases[fid]["expected"], answer, f"{fid} expected result")
        equal(actual[fid], answer, f"{fid} API result")
    return rows, growth, cash


def load_inputs():
    return (
        read_json(HERE / "sec_evidence.json"),
        read_json(HERE.parent / "tests/fixtures/acceptance.json"),
        read_json(HERE / "responses.json"),
    )


def check_review(rows, review):
    saved = unique((r["ID"], r) for r in review)
    equal(set(saved), set(rows), "review IDs")
    for key, row in rows.items():
        equal({k: saved[key][k] for k in row}, row, f"{key} review")


def main():
    rows, growth, cash = verify(*load_inputs())
    with (HERE / "review.csv").open(encoding="utf8", newline="") as stream:
        check_review(rows, csv.DictReader(stream))
    print(
        f"Offline SEC evidence replay: {len(rows)}/20 reconciled. Growth {growth}%. Cash less capex {cash} USD millions."
    )


if __name__ == "__main__":
    main()

"""Build the offline analyst handoff and cross-check the checked-in original citations."""

import json
import re
from pathlib import Path

from .check_financial_evidence import HERE, equal, load_inputs, read_json, verify


def entries(audit):
    sec, contract, outputs = load_inputs()
    rows, growth, cash = verify(sec, contract, outputs)
    equal(set(audit["facts"]), set(rows), "citation coverage")
    equal(set(audit["documents"]), set(sec["documents"]), "filing coverage")
    equal((audit["cases"], audit["citation_occurrences"]), (28, 24), "API coverage")
    equal(
        audit["calculations"],
        {c["id"]: c["expected"] for c in contract["cases"] if c["id"] in {"FCF", "YOY"}},
        "calculations",
    )
    sources = set()
    records = []
    for key, doc in audit["documents"].items():
        original = sec["documents"][key]
        equal(doc["url"], original["url"], key)
        equal(doc["source_pages"], 3 + len(original["reports"]), key)
        equal(sum(doc["scopes"].values()), doc["chunks"], key)
        if not all(re.fullmatch("[0-9a-f]{64}", doc[k]) for k in ("sha256", "revision")):
            raise ValueError(f"Bad source or revision digest for {key}")
    for fid, row in rows.items():
        fact = audit["facts"][fid]
        url = fact["url"]
        base, _, anchor = url.partition("#")
        equal(base, row["SEC filing"], fid)
        if not re.fullmatch(r"[\w.:-]+", anchor) or url in sources:
            raise ValueError(f"Missing or repeated link for {fid}")
        sources.add(url)
        for field, name in {
            "value": "Recomputed",
            "period_end": "Period end",
            "concept": "Concept",
            "unit": "Unit",
        }.items():
            equal(fact[field], row[name], fid)
        doc = sec["documents"][fid.split("_", 1)[0]]
        records.append(
            {
                "id": fid,
                "filing": f"{row['Ticker']} FY{doc['fy']}",
                "period": row["Period end"],
                "row": row["Row"],
                "amount": row["As printed"],
                "unit": row["Unit"],
                "statement": row["Statement"],
                "page": row["Page"],
                "source": url,
                "rendered": row["SEC rendering"],
                "concept": row["Concept"],
                "context": fact["context_id"],
                "value": fact["value"],
            }
        )
    return records


def markdown(audit):
    records = entries(audit)
    docs = audit["documents"]
    count = sum(doc["chunks"] for doc in docs.values())
    fragments = sum(doc["unique_search_anchors"] for doc in docs.values())
    top = sum(doc["scopes"].get("document", 0) for doc in docs.values())
    lines = [
        "# Original 10-K citation register",
        "",
        f"Run on {audit['checked_utc'][:10]} UTC · Chromium {audit['chromium']} · Automated verification",
        "",
        "All 20 figures link to their original inline facts. The two calculations reuse four of these links. Both API routes returned identical results for 28 cases. The SEC statement links show the XBRL rendering of each filing.",
        "",
        "| Filing | Statement row | Printed value | Unit | Original cell | SEC table |",
        "|---|---|---:|---|---|---|",
    ]
    for r in records:
        lines.append(
            f"| {r['filing']} | {r['row']} | {r['amount']} | {r['unit']} | [p. {r['page']}]({r['source']}) | [Table]({r['rendered']}) |"
        )
    lines += ["", "## Calculation inputs", ""]
    for key, title in (
        ("YOY", "Microsoft FY2024 to FY2025 revenue growth"),
        ("FCF", "Microsoft FY2025 operating cash flow less capital spending"),
    ):
        answer = audit["calculations"][key]
        first, second = (audit["facts"][fid] for fid in answer["evidence"])
        one = f"[{first['value']}]({first['url']})"
        two = f"[{second['value']}]({second['url']})"
        formula = f"100 × ({one} − {two}) ÷ {two}" if key == "YOY" else f"{one} − abs({two})"
        lines.append(f"- {title} · {formula} = **{answer['value']} {answer['unit']}**")
    lines += [
        "",
        "## Audit scope",
        "",
        f"All {count:,} stored passage locations resolve to their exact source text. Chromium checked {fragments:,} distinct search fragments across the four documents. {top} passages have a filing-level link and an exact HTML location because the source provides no suitable fragment. Search links can identify a containing block or section. All numerical citations point to individual facts.",
        "",
        "The SEC returned all 20 requested pages. Each primary document matched the stored bytes on a second download. The browser checked visibility and navigation using the captured bytes with external content disabled. No independent human approval is implied.",
        "",
        "[Recorded source hashes and locators](originals.json) · [Reproduction instructions](README.md) · [Arithmetic review](FINANCIAL_REVIEW.md)",
        "",
    ]
    return "\n".join(lines)


def main():
    audit = read_json(HERE / "originals.json")
    records = entries(audit)
    equal((HERE / "ORIGINALS.md").read_text(encoding="utf8"), markdown(audit), "register")
    template = (HERE / "review_template.html").read_text(encoding="utf8")
    payload = json.dumps(records, ensure_ascii=True).replace("<", r"\u003c")
    report = template.replace("<!-- FINRAG_DATA -->", payload)
    dest = Path(".finrag/financial-review.html")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(report, encoding="utf8")
    print(f"Checked {len(records)} citations. Open {dest}")


if __name__ == "__main__":
    main()

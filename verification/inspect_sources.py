"""Validate the archived EDGAR responses using strict XML and the independent SEC tables."""

from collections import Counter
from datetime import date
from hashlib import sha256
from urllib.parse import unquote, urlsplit

from lxml import etree, html

from .fetch_sources import LIVE
from .ingest_originals import require

IX = "{http://www.xbrl.org/2013/inlineXBRL}"
XBRL = "{http://www.xbrl.org/2003/instance}"


def content(node):
    return " ".join("".join(node.itertext()).split())


def source(directory, url):
    return (directory / url.rsplit("/", 1)[-1]).read_bytes()


def inspect_reports(doc):
    directory = LIVE / doc["accession"]
    index = html.fromstring(source(directory, doc["filing_detail"]))
    header = content(index)
    for field in ("accession", "cik", "period_end", "filed", "accepted_as_displayed"):
        require(doc[field] in header, f"index: {field}")
    name = doc["url"].split("/")[-1]
    primary = [r for r in index.xpath("//tr") if name in content(r) and "10-K" in content(r)]
    require(len(primary) == 1 and "iXBRL" in content(primary[0]), "primary document")
    cover = html.fromstring(source(directory, doc["cover"]))
    entries = [[content(c) for c in row] for row in cover.xpath('//table[@class="report"]//tr')]
    end = date.fromisoformat(doc["period_end"]).strftime("%b. %d, %Y")
    for label, value in {
        "Document Type": "10-K",
        "Amendment Flag": "false",
        "Document Period End Date": end,
        "Document Fiscal Year Focus": str(doc["fy"]),
        "Document Fiscal Period Focus": "FY",
        "Entity Central Index Key": doc["cik"],
        "Trading Symbol": doc["issuer"],
    }.items():
        require(
            any(row and row[0] == label and value in row[1:] for row in entries), f"cover: {label}"
        )
    for number, report in doc["reports"].items():
        root = html.fromstring(source(directory, report["rendered"]))
        rows = root.xpath('//table[@class="report"]//tr')
        require(report["statement"].upper() in content(rows[0]).upper(), "statement heading")
        require("$ in Millions" in content(rows[0]), "statement scale")
        instant = number == "R4"
        if not instant:
            require("12 Months Ended" in content(rows[0]), "annual column")
        require(content(rows[0][1] if instant else rows[1][0]) == end, "rendering date")
        for metric, cell in doc["facts"].items():
            if cell["report"] != number:
                continue
            target = "defref_" + cell["concept"].replace(":", "_")
            hits = [
                r
                for r in rows
                if len(r) > 1
                and content(r[0]) == cell["rendered_row"]
                and any("'" + target + "'" in a for a in r[0].xpath(".//@onclick"))
            ]
            # The consolidated row precedes any product and services breakdown.
            require(
                hits and content(hits[0][1]).removeprefix("$ ") == cell["rendered"],
                f"SEC rendering: {metric}",
            )
    return source(directory, doc["url"])


def inspect_chunks(snap, root, ids):
    scopes = Counter()
    anchors = set()
    order = {n: i for i, n in enumerate(root.iter())}
    for item in snap.records:
        path, offset = item.locator.rsplit("@", 1)
        (block,) = root.xpath(path)
        if item.is_table:
            require(block.tag == "tr" and offset == "0", "row position")
            cells = [content(c) for c in block.iterchildren("th", "td")]
            value = " | ".join(c for c in cells if c)
        else:
            value = " ".join(content(block).split()[int(offset) : int(offset) + 224])
        require(value == item.text, f"chunk content: {item.locator}")
        require(item.url.partition("#")[0] == snap.filing.url, "search source")
        scope = item.link_scope
        scopes[scope] += 1
        fragment = unquote(urlsplit(item.url).fragment)
        if not fragment:
            require(scope == "document", "missing search anchor")
            continue
        target = ids[fragment]
        anchors.add(fragment)
        if scope == "block":
            require(target is block or block in target.iterancestors(), "anchor outside block")
        elif scope == "container":
            require(target in block.iterancestors(), "wrong container")
        else:
            require(
                scope == "section"
                and order[target] < order[block]
                and target.tag in {"p", "div", "h1", "h2", "h3", "h4"},
                "wrong section",
            )
    return {"scopes": dict(scopes), "unique_search_anchors": len(anchors)}


class Original:
    def __init__(self, doc, snap):
        self.doc = doc
        self.snap = snap
        body = inspect_reports(doc)
        require(
            body == snap.source and sha256(body).hexdigest() == snap.filing.sha256,
            f"SEC bytes changed: {doc['accession']}",
        )
        self.html = html.fromstring(body, parser=html.HTMLParser(no_network=True, encoding="utf-8"))
        xml = etree.fromstring(body, etree.XMLParser(resolve_entities=False, no_network=True))
        self.xml_ids = {el.get("id"): el for el in xml.iter() if el.get("id")}
        self.html_ids = {el.get("id"): el for el in self.html.iter() if el.get("id")}
        require(
            len(self.xml_ids) == len(xml.xpath("//*[@id]"))
            and len(self.html_ids) == len(self.html.xpath("//*[@id]"))
            and self.xml_ids.keys() == self.html_ids.keys(),
            "duplicate or inconsistent IDs",
        )
        self.search = inspect_chunks(snap, self.html, self.html_ids)

    def check(self, item, fact, metric):
        doc = self.doc
        cell = doc["facts"][metric]
        url = item["url"]
        ident = urlsplit(url).fragment
        require(ident and url == doc["url"] + "#" + ident, "wrong citation URL")
        require(
            item["revision"] == self.snap.revision
            and item["document_sha256"] == self.snap.filing.sha256,
            "stale citation",
        )
        for key, field in {
            "accession": "accession",
            "cik": "cik",
            "ticker": "issuer",
            "fiscal_year": "fy",
            "filed": "filed",
        }.items():
            require(item[key] == doc[field], key)
        for field in ("value", "unit", "row", "period_end", "period_type"):
            require(item[field] == fact[field], field)
        require(item["statement"].casefold() == fact["statement"].casefold(), "statement")
        require(item["metric"] == metric and item["concept"] == cell["concept"], "metric")
        node = self.xml_ids[ident]
        el = self.html_ids[ident]
        require(self.html.xpath(item["locator"]) == [el], "HTML path")
        require(
            node.tag == IX + "nonFraction" and node.get("name") == cell["concept"], "inline tag"
        )
        require(
            content(node) == content(el) == item["display"] == cell["printed"].strip("()"),
            "display amount",
        )
        require(node.get("contextRef") == item["context_id"], "context link")
        ctx = self.xml_ids[item["context_id"]]
        require(
            ctx.tag == XBRL + "context"
            and not ctx.xpath(".//*[local-name()='segment' or local-name()='scenario']"),
            "consolidation",
        )
        require(ctx.findtext(f"{XBRL}entity/{XBRL}identifier") == doc["cik"], "context issuer")
        period = ctx.find(XBRL + "period")
        if metric == "assets":
            require(
                len(period) == 1
                and period.findtext(XBRL + "instant") == doc["period_end"]
                and item["period_start"] is None,
                "balance date",
            )
        else:
            expected_start = {
                "M24": "2023-07-01",
                "M25": "2024-07-01",
                "A24": "2023-10-01",
                "G24": "2024-01-01",
            }[fact["document"]]
            require(
                period.findtext(XBRL + "startDate") == item["period_start"] == expected_start
                and period.findtext(XBRL + "endDate") == doc["period_end"],
                "duration",
            )
        unit = self.xml_ids[node.get("unitRef")]
        eps = metric.startswith("eps_")
        require(unit.tag == XBRL + "unit", "unit reference")
        if eps:
            require(
                unit.findtext(f"{XBRL}divide/{XBRL}unitNumerator/{XBRL}measure") == "iso4217:USD"
                and unit.findtext(f"{XBRL}divide/{XBRL}unitDenominator/{XBRL}measure")
                == "xbrli:shares",
                "per share unit",
            )
        else:
            require(unit.findtext(XBRL + "measure") == "iso4217:USD", "currency")
        require(
            int(node.get("scale", "0")) == item["scale"] == (0 if eps else 6)
            and node.get("sign", "") == item["sign"] == "",
            "sign or scale",
        )
        row = next(el.iterancestors("tr"))
        label = next(content(c) for c in row if content(c))
        require(label == fact["row"].split(" / ")[-1], "printed label")
        position = 1
        for td in row.iterchildren("td", "th"):
            width = int(td.get("colspan", "1"))
            if td in el.iterancestors():
                require(
                    item["column"]
                    == {"first_column": position, "last_column": position + width - 1},
                    "column",
                )
                break
            position += width
        else:
            raise ValueError("no containing cell")
        peers = [n for n in row.iter("ix:nonfraction") if n.get("name") == cell["concept"]]
        require(peers[doc["primary_column"] - 1] is el, "wrong annual column")
        return {
            key: item[key]
            for key in (
                "url",
                "concept",
                "context_id",
                "period_start",
                "period_end",
                "column",
                "locator",
                "value",
                "unit",
            )
        }

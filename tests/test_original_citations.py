"""Regression tests for structures in the original 10-Ks. No network or model files."""

from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest
from annual_samples import annual

from finrag.facts import Facts
from finrag.filings import FilingError, tree
from finrag.search import chunks
from verification.inspect_sources import inspect_chunks


def test_comment_before_statement_and_repeated_net_income(make_filing):
    markup = annual("ms24").replace("<table>", "<!--page break--><table>", 1)
    # A repeated net income cell in a different statement must not win.
    extra = markup.split("<tr><td>Net income")[1].split("</tr>")[0]
    markup += (
        "<h3>Cash flows statements</h3><!--page--><table><tr><td>Net income"
        + extra.replace("88,136", "6,000").replace('id="fact-', 'id="duplicate-')
        + "</tr></table>"
    )
    filing, body = make_filing("ms24", markup)
    snap = SimpleNamespace(filing=filing, source=body, revision="test")
    item = Facts(snap).get("net_income")
    assert item["value"] == "88136"
    (node,) = tree(body).xpath(item["locator"])
    assert node.get("id") == urlsplit(item["url"]).fragment == "fact-NetIncomeLoss"


def test_chunk_links_are_scoped_and_paths_resolve_in_unmodified_html(make_filing):
    filing, source = make_filing(
        "ms24",
        """
    <div hidden id="secret">hidden</div>
    <div id="section">Part 1</div>
    <p>General background</p>
    <ix:continuation id="outer"><p>Related note</p></ix:continuation>
    <table><tr><td>Sales</td><td><ix:nonFraction id="amount">100</ix:nonFraction></td></tr></table>
    <p id="repeated">Conflicting ID</p><p id="repeated">Repeated ID</p>
    """,
    )
    records = chunks(filing, source)
    lookup = {r.text: r for r in records}
    assert "hidden" not in lookup
    assert lookup["General background"].link_scope == "section"
    assert lookup["Related note"].link_scope == "container"
    assert lookup["Sales | 100"].link_scope == "block"
    assert lookup["Sales | 100"].url.endswith("#amount")
    assert all(not item.url.endswith("#repeated") for item in records)
    root = tree(source)
    ids = {node.get("id"): node for node in root.iter() if node.get("id")}
    summary = inspect_chunks(SimpleNamespace(filing=filing, records=records), root, ids)
    assert summary["unique_search_anchors"] == 3
    assert summary["scopes"]["document"] > 0


@pytest.mark.parametrize(
    "attribute", ["hidden", 'style="visibility: hidden"', 'style="display: none"']
)
def test_invisible_fact_is_not_citable(make_filing, attribute):
    filing, body = make_filing(
        "ms24", annual("ms24").replace("<ix:nonFraction ", f"<ix:nonFraction {attribute} ", 1)
    )
    with pytest.raises(FilingError, match="missing_evidence"):
        Facts(SimpleNamespace(filing=filing, source=body, revision="test")).get("revenue")


def test_duplicate_fact_id_rejects_ambiguous_fragment(make_filing):
    filing, body = make_filing("ms24", annual("ms24") + '<p id="fact-NetIncomeLoss">duplicate</p>')
    with pytest.raises(FilingError, match="unresolved_anchor"):
        Facts(SimpleNamespace(filing=filing, source=body, revision="test")).get("net_income")

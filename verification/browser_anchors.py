"""Chromium fragment checks using exact SEC bytes, with no outbound browser requests."""

import json
import os
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

from playwright.sync_api import sync_playwright

DATA = Path(os.environ.get("FINRAG_DATA_DIR", ".finrag/originals"))


def verify_page(browser, url, raw, targets, citations):
    page = browser.new_page(java_script_enabled=False, service_workers="block")

    def offline(route):
        if route.request.resource_type == "document" and route.request.url == url:
            route.fulfill(status=200, body=raw, content_type="text/html")
        else:
            route.abort()

    try:
        page.route("**/*", offline)
        page.goto(url, wait_until="domcontentloaded")
        counts = page.evaluate("""() => {
            const ids = {};
            for (const el of document.querySelectorAll('[id]')) {
                ids[el.id] = (ids[el.id] || 0) + 1;
            }
            return ids;
        }""")
        xml_ids = [
            element.get("id") for element in ElementTree.fromstring(raw).iter() if element.get("id")
        ]
        if (
            len(xml_ids) != len(counts)
            or set(xml_ids) != counts.keys()
            or any(count != 1 for count in counts.values())
        ):
            raise ValueError("XML and browser ID sets disagree")
        if any(counts.get(key) != 1 for key in targets):
            raise ValueError("Missing or duplicate browser fragment")
        for fid, fact in citations.items():
            page.goto(fact["url"])
            target = page.locator(":target")
            if (
                target.count() != 1
                or not target.is_visible()
                or target.get_attribute("id") != urlsplit(fact["url"]).fragment
                or target.get_attribute("name") != fact["concept"]
                or target.get_attribute("contextref") != fact["context_id"]
                or target.inner_text().strip().replace(",", "") != fact["value"].lstrip("-")
            ):
                raise ValueError(f"Wrong browser target for {fid}")
            box = target.bounding_box()
            if not box or box["y"] + box["height"] <= 0 or box["y"] >= page.viewport_size["height"]:
                raise ValueError(f"Fragment did not scroll to {fid}")
        return len(counts)
    finally:
        page.close()


def main():
    report = json.loads((DATA / "audit.json").read_text(encoding="utf8"))
    with (
        sync_playwright() as driver,
        closing(
            sqlite3.connect((DATA / "filings.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
        ) as db,
    ):
        browser = driver.chromium.launch(headless=True)
        for key, doc in report["documents"].items():
            raw, chunks = db.execute(
                "SELECT source, records FROM versions WHERE revision=?", (doc["revision"],)
            ).fetchone()
            if sha256(raw).hexdigest() != doc["sha256"]:
                raise ValueError(f"Document changed for {key}")
            targets = {unquote(urlsplit(r["url"]).fragment) for r in json.loads(chunks)} - {""}
            citations = {k: v for k, v in report["facts"].items() if k.startswith(key + "_")}
            count = verify_page(browser, doc["url"], raw, targets, citations)
            if count != doc["document_ids"] or len(targets) != doc["unique_search_anchors"]:
                raise ValueError("Inconsistent DOM counts")
            print(
                key,
                count,
                "IDs,",
                len(targets),
                "search anchors,",
                len(citations),
                "visible targets",
                flush=True,
            )
        report["chromium"] = browser.version
        browser.close()
    (DATA / "browser-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()

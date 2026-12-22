"""Smoke-test the generated analyst page locally. Run after verification.register."""

import csv
import io
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    root = Path(".finrag")
    audit = json.loads(Path("verification/originals.json").read_text())
    with sync_playwright() as driver:
        browser = driver.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1366, "height": 920})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto((root / "financial-review.html").resolve().as_uri())
        assert page.locator("#rows tr").count() == 20, errors
        assert page.locator("#growth").inner_text() == "14.93%"
        assert page.locator("#cash").inner_text() == "$71,611 million"
        assert page.locator("#pending").inner_text() == "20 of 20 pending"
        urls = page.locator("#rows tr td:nth-child(4) a:first-child").evaluate_all(
            "(links) => links.map(a=>a.href)"
        )
        assert set(urls) == {r["url"] for r in audit["facts"].values()}

        page.locator("#filing").select_option("MSFT FY2024")
        assert page.locator("#rows tr").count() == 9
        page.locator("#filter").fill("earnings per share")
        assert page.locator("#rows tr").count() == 2
        page.locator("#rows .note").first.fill('=1+2,"quote"')
        page.locator("#rows select").first.select_option("Exception")
        page.locator("#state").select_option("Exception")
        assert (
            page.locator("#rows tr").count() == 1
            and page.locator("#pending").inner_text() == "19 of 20 pending"
        )
        with page.expect_download() as info:
            page.locator("#download").click()
        rows = list(csv.DictReader(io.StringIO(info.value.path().read_text(encoding="utf8"))))
        assert len(rows) == 20
        changed = [r for r in rows if r["review"] == "Exception"]
        assert len(changed) == 1 and changed[0]["note"] == '\'=1+2,"quote"'
        page.set_viewport_size({"width": 390, "height": 844})
        page.reload()
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        assert page.locator("#pending").inner_text() == "20 of 20 pending"
        assert not errors, errors
        print(
            "20/20 URLs, both formulas, desktop, mobile, filters, notes, status, CSV and reload passed"
        )
        browser.close()


if __name__ == "__main__":
    main()

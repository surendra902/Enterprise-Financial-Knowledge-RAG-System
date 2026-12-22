# Verification runbook

There are three checks. CI runs the first one and checks the saved register. The original-document checks need a local model installation and public SEC access. They never run automatically on a pull request.

## 1. Offline regression suite

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python verification/check_financial_evidence.py
python -m verification.register
```

The register command checks the [saved evidence](originals.json) and renders a local review page at `.finrag/financial-review.html`. Its CSV export captures human annotations separately from the recorded automated results.

The tests use shortened synthetic inline documents. Their example IDs exist only in those test documents. The separate [financial review](FINANCIAL_REVIEW.md) records the statement pages and reconciles all 20 amounts from other statement components. The [contract](../tests/fixtures/acceptance.json) specifies both calculations, evidence order and six non-answer outcomes.

## 2. Ingest and compare the originals

Use a dedicated local checkout, one worker and an empty private data directory. Install the [model dependencies](../requirements-models.txt), set both local model paths and use the same Python environment that runs the service. These commands use PowerShell.

```powershell
$env:FINRAG_DATA_DIR = ".finrag/originals"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:EDGAR_IDENTITY = Read-Host "SEC contact name and monitored email"
python -m verification.ingest_originals
python -m verification.fetch_sources
Remove-Item Env:EDGAR_IDENTITY
python -m verification.verify_originals
```

Stop on any failure. Review the [SEC access policy](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) and avoid parallel downloads. The first command generates ephemeral credentials in the process and calls the FastAPI ingestion endpoint through HTTPX's ASGI transport. It uses the real SEC submissions API and local encoder. It writes one SQLite snapshot per filing. The second run retrieves each unique SEC document, filing detail page, cover and financial statement rendering into the private directory. It does not send any project files.

The verifier starts a fresh application instance, checks readiness and compares every original byte to the second download. A difference fails verification, including a change in server-injected scripts. Inspect the difference before deciding whether to repeat the capture. The source hash identifies the exact delivered HTML.

For each original the verifier checks these conditions.

- The CIK, accession, filing date, accepted timestamp on the filing detail page, fiscal year, form and amendment flag match the reviewed metadata.
- Each source row has the expected statement, period, concept and amount in the SEC-rendered tables.
- The complete search index resolves to the original HTML, including the word range, table text and scope of each returned URL. A document-level URL has no invented fragment. The exact passage location is in the HTML XPath before the final `@word_offset`.
- Both hybrid search and reranked search return stored passages from that revision. These are integrity checks. They do not measure retrieval quality.
- All 28 questions pass on the regular and streaming routes. Every numerical citation resolves by unique ID and XPath in the original. A second strict XML parse checks the actual inline fact, issuer, period, unit, sign and scale. The verifier checks every repeated operand against the same source.
- The [offline checker](check_financial_evidence.py) recalculates both formulas and the 20 source amounts against the new outputs.

Successful runs write `audit.json` and `original-responses.json` inside the private data directory. Only a successful full run generates a new report. Use a new directory for each independent run so an earlier report cannot be mistaken for a new one.

## 3. Check visible targets in Chromium

Use a local Playwright installation with Chromium. Run these commands from the project root with the same `FINRAG_DATA_DIR`.

```bash
python -m pip install playwright
python -m playwright install chromium
python -m verification.browser_anchors
python -m verification.check_review_page
```

The browser receives the exact previously fetched HTML at the original document URL using local request interception. Scripts and external resources are disabled. The browser resolves each numerical URL fragment to a single visible `:target` in the viewport and matches the concept, context and displayed digits. It counts every indexed search anchor in the browser DOM. The result is `browser-audit.json`. This isolates browser navigation from repeated SEC downloads.

The final command also exercises the saved review page in Chromium. It checks the desktop and mobile layouts, original links, both calculations, search filters, review status and CSV export.

Keep the raw HTML, model files, database, headers, temporary credentials and contact address private. Only publish reviewed evidence metadata. A passing report covers this specific regression set and does not constitute independent financial sign-off.

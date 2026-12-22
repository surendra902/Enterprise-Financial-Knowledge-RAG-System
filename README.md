# FinRAG · SEC financial research pilot

This branch is an offline-tested private pilot. It supports original 10-K documents with inline XBRL cover facts. Use a separate instance and data directory per research team. Commercial rights, live SEC compatibility, deployment security, broad answer quality and load capacity require separate sign-off.

## Data and search

- Select the issuer by CIK, filter to original 10-Ks and validate the fiscal-year focus, fiscal-period focus and report end on the cover. A missing or ambiguous filing stops ingestion. A date-only cutoff requires both filing and acceptance by that day.
- Store the original document, manifest, source digest, search records, parser and embedding revisions, and float vectors together in SQLite. A replacement becomes active only after both indexes pass validation. The original bundled Qdrant and pickle indexes were mislabeled and are incompatible. Re-ingest from clean sources. Keep the database private and back it up.
- Reconstruct in-memory Qdrant and BM25 from the selected snapshot for each search. Compare Qdrant payloads and BM25 token counts with the original records. Fuse rankings with RRF. Optionally rerank with MiniLM using its token limit. Search returns passages with source URLs and document locations. A high rank alone is insufficient to publish a financial answer.
- Open-ended generation, HyDE, raw token streaming and semantic answer reuse are disabled. The pilot requires neither Redis nor Ollama. This intentionally changes the original response schema. Clients must check status before using a result.

## Run locally

Use Python 3.11 and a virtual environment. For an offline install use a populated wheel cache or a trusted local wheel directory. The service does not fetch model weights on startup.

```powershell
# Start in the local codex/verified-finrag checkout or an unpacked source archive.
uv venv --python 3.11 .venv
uv pip install -r requirements-dev.txt
./.venv/Scripts/python.exe -m pytest -q
```

Ingestion and search require `requirements-models.txt` plus a local BAAI/bge-small-en-v1.5 snapshot with safetensors. Reranking requires a local cross-encoder/ms-marco-MiniLM-L6-v2 snapshot. Set `FINRAG_BGE_PATH` and optionally `FINRAG_RERANKER_PATH`. The optional model test runs when both paths are set. Published snapshot fingerprints include the embedding model files. Reindex after changing them.

Use independently generated secrets for `FINRAG_READER_KEY` and `FINRAG_ADMIN_KEY` (at least 32 characters each). The API accepts a bearer token for the specific role. Permissions are limited to one local trust domain. Bind only to loopback and keep secrets out of source and logs.

```powershell
$env:FINRAG_DATA_DIR = ".finrag"
$env:FINRAG_READER_KEY = & ./.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
$env:FINRAG_ADMIN_KEY = & ./.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
./.venv/Scripts/python.exe -m uvicorn api:app --host 127.0.0.1 --workers 1
```

- Public `GET /health` reports process liveness. `GET /ready` returns 503 on a missing or invalid active snapshot.
- Admin `POST /ingest` takes `{"ticker":"MSFT","year":2024}`. For a live run set `EDGAR_IDENTITY` to a real name and monitored contact email first. This sends that identity to the SEC. The downloader uses [submissions](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) and a single-process rate limiter below the [SEC access limit](https://www.sec.gov/about/webmaster-frequently-asked-questions). Ingestion is synchronous. Run a single worker. No live download is needed to run the tests.
- Reader `POST /search` takes `{"query":"What were the primary risks?","ticker":"MSFT","year":2024,"top_k":6,"use_reranker":false}`. Optional `as_of` uses ISO dates. Results are restricted to that filing.
- Reader `POST /query` and `POST /query/stream` share the same answer policy. SSE clients receive progress, then a completed result or a typed error, then done. Legacy cache management routes are retired.

## Verified numerical answers

Use the reader key with either query endpoint. A minimal request for an already indexed filing looks like this.

```json
{"query":"What was total revenue?","ticker":"MSFT","fiscal_year":2024}
```

For a comparison, provide fiscal years in increasing order. The operands come from separate original filings.

```json
{"query":"Revenue growth","ticker":"MSFT","fiscal_years":[2024,2025],"as_of":"2025-08-01"}
```

Use `year` or `fiscal_year` for one year. Always send a ticker and explicit period. The supported question language covers consolidated revenue, cost of revenue, operating income, net income, basic and diluted EPS, total assets, cash from operations and signed cash flow for additions to property and equipment. The two formulas are revenue growth and operating cash flow less capex. The parser intentionally rejects unsupported qualifiers, ambiguous questions, unrecognized company names, segment facts and other formulas.

Only `verified` responses contain an answer. Values are decimal strings. Each evidence object records issuer, fiscal year, accession, source digest, revision, URL fragment, HTML path, statement, row, column span, context, concept, unit, sign and scale. References in the answer use the order of the evidence array. Check the status before displaying the answer. Do not substitute zeros for missing values.

| Outcome | Client action |
|---|---|
| `verified` | Show the value, unit, calculation and all source references. |
| `clarify` | Ask for the missing or conflicting input. |
| `abstain` | Explain the missing data or unsupported question. |
| `needs_review` | Withhold the value and escalate to a qualified reviewer. A review queue is not implemented yet. |
| HTTP error or SSE `error` | Discard partial UI state. No answer is available. |

The inline parser is deliberately narrow. It requires recognizable English cover facts, U.S. GAAP concepts, compatible statement headings and row labels, USD units, unique fact IDs and a matching consolidated context. This is a subset of inline XBRL. An unsupported layout can result in abstention even if a person can read the value. A verification status describes the service's evidence checks on the active source. It does not certify the authenticity of an input document.

## Offline acceptance checks

The tests use abbreviated synthetic HTML and the audited accession metadata. Source snippets and fixture IDs are local test data. **Do not treat their generated URL fragments as live SEC citations.** The original [28-case contract](tests/fixtures/acceptance.json) is used only by tests. The normal test run uses a tiny test encoder. For a real offline embedding and reranking run, install `requirements-models.txt`, set both local model paths described above and run the commands below. All tests block outbound Python socket connections except loopback.

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:FINRAG_TEST_USE_BGE = "1"
$env:FINRAG_TEST_OUTPUT = "$env:TEMP/finrag-test-responses.json"
./.venv/Scripts/python.exe -X utf8 -m pytest -q
./.venv/Scripts/ruff.exe check api.py pipeline.py utils.py finrag tests
```

[Verification record and remaining gates](VERIFICATION.md)

## Recovery

Each successful ingestion returns a revision. Keep an operator log of known-good revisions. To roll back offline, open `finrag.store.Store` with the same data directory and call `restore(revision)`. It revalidates the source and both indexes in a transaction. To remove a filing from search, call `deactivate(ticker, year)`. Prior versions remain in the local database for recovery. Deactivation is not a destructive erasure or a retention policy.

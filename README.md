# FinRAG | Financial research with SEC citations

[![Verification](https://github.com/surendra902/Enterprise-Financial-Knowledge-RAG-System/actions/workflows/verify.yml/badge.svg?branch=codex%2Fverified-finrag)](https://github.com/surendra902/Enterprise-Financial-Knowledge-RAG-System/actions/workflows/verify.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)

FinRAG helps analysts search annual reports and check financial answers against the exact cells in an original SEC 10-K. It combines BM25 keyword search, BGE embeddings, Qdrant and optional MiniLM reranking. A separate numerical path reads inline XBRL, checks the accounting context and calculates answers with decimal arithmetic.

**Scope** · Single-team research pilot · Original US GAAP 10-Ks · USD · Local model inference

[20 original citations](verification/ORIGINALS.md) · [Evidence and limitations](VERIFICATION.md) · [Financial review](verification/FINANCIAL_REVIEW.md) · [Reproduce the checks](verification/README.md) · [API examples](#api-examples)

## Example research question

> How much did Microsoft’s revenue grow from FY2024 to FY2025?

| Source | Reported revenue | Evidence |
|---|---:|---|
| Microsoft FY2024 | $245,122 million | [Annual income statement, p. 56](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/msft-20240630.htm#F_3c083f9d-9cbe-4037-b6c1-310e199227a1) |
| Microsoft FY2025 | $281,724 million | [Annual income statement, p. 50](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm#F_54f7ed46-65f2-456a-a77a-3c4b7593c6fb) |

**14.93% growth** follows from `100 × (281724 − 245122) ÷ 245122`, rounded half up to two decimal places. The response includes both original filings, their SHA-256 digests, the source fragments, periods, units and the ordered operands.

## What passed on the original filings

| Coverage | Recorded result |
|---|---|
| Original SEC 10-Ks | Microsoft FY2024 and FY2025, Apple FY2024, Alphabet FY2024 |
| Source fidelity | All four indexed files matched a second SEC download byte for byte |
| Statement citations | 20 unique source cells and four repeated formula operands verified |
| API replay | 28 of 28 cases matched on both JSON and SSE routes |
| Search evidence | 7,741 passage locations and 2,645 distinct search anchors checked |

These results cover a defined regression set. See the [exact citations](verification/ORIGINALS.md) and [raw verification metadata](verification/originals.json). Independent financial sign-off is still pending.

## Review the evidence locally

Run `python -m verification.register` from a checkout with Python 3.11. It checks the saved evidence and builds `.finrag/financial-review.html` using only the standard library. Open it to filter by filing, inspect a source, record exceptions and export all rows to CSV. The page keeps edits in memory until it closes. No model or SEC credentials are needed to review the saved results.

![FinRAG local financial review with annual figures, SEC links, reviewer notes and CSV export](docs/financial-review.png)

## How it works

```mermaid
flowchart LR
    A[EDGAR submissions] --> B{Issuer, form and fiscal period}
    B -->|Match| C[Original inline XBRL]
    B -->|Ambiguous| D[Withhold result]
    C --> E[(Versioned SQLite storage)]
    E --> F[BM25 and Qdrant vector search]
    F --> G[Rank fusion and optional MiniLM]
    G --> H[Search passages with locations]
    E --> I[Check context, unit, row and anchor]
    I --> J[Decimal calculations]
    J --> K[Recheck evidence before responding]
    K --> L[Answer with citations]
    K -->|Unresolved| D
```

- **Filing identity.** Resolve ticker to CIK and match fiscal year using the cover and report period. Date cutoffs check both filing and acceptance. A later comparative column cannot replace an earlier filing.
- **Search.** Index whole table rows and overlapping narrative passages. Both search indexes use the same versioned records. Reciprocal rank fusion combines lexical and vector results.
- **Financial answers.** Support revenue, cost of revenue, operating income, net income, basic and diluted EPS, total assets, operating cash flow and signed additions to property and equipment. Derive revenue growth or operating cash flow less absolute capital spending.
- **Evidence.** A numerical citation identifies the statement, row, column, period, unit, inline fact, source revision and URL fragment. Search passages include an HTML path and word offset. `link_scope` distinguishes a block, containing element, section or document link.
- **Controlled output.** Ambiguous periods, incompatible units, conflicting facts and unresolved anchors withhold the answer. The service does not use generative text, a semantic answer cache or a remote inference API.

## Quick start

Use Python 3.11. Run the commands from the repository root. The first test suite uses synthetic annual reports and runs without SEC credentials or model downloads.

```bash
python -m venv .venv
# Linux or macOS
source .venv/bin/activate
# Windows PowerShell users can instead run .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
python verification/check_financial_evidence.py
```

### Configure the service

For ingestion and search, install the local model dependencies and provide a trusted local [BGE small English v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) snapshot with safetensors. [MiniLM L6](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) is optional for reranking. Store models and secrets outside version control. Review model and data rights for your use case.

```bash
python -m pip install -r requirements-models.txt
```

| Environment variable | Purpose |
|---|---|
| `FINRAG_DATA_DIR` | Private storage directory. Defaults to `.finrag`. |
| `FINRAG_BGE_PATH` | Local BGE model directory for ingestion and search. |
| `FINRAG_RERANKER_PATH` | Optional local MiniLM directory. Required for the original-document verification run. |
| `FINRAG_READER_KEY` | Reader bearer secret. Use at least 32 random characters. |
| `FINRAG_ADMIN_KEY` | Separate bearer secret for ingestion. |
| `EDGAR_IDENTITY` | Name or organization and monitored email for live SEC requests. Sent to the SEC in the User-Agent header. |

The following PowerShell example generates temporary keys for one local session. Start the client shell from that session before launching the server if you want it to inherit the same keys. Set the model paths first. To use existing verified snapshots from the original-document replay, set `FINRAG_DATA_DIR` to `.finrag/originals`.

```powershell
$env:FINRAG_READER_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:FINRAG_ADMIN_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:EDGAR_IDENTITY = Read-Host "SEC contact name and email"
python -m uvicorn api:app --host 127.0.0.1 --port 8000 --workers 1
```

Use one worker, keep the service on loopback and consult the [SEC fair access guidance](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data). Ingestion runs synchronously and can take several minutes on CPU. The local API documentation is available at [localhost:8000/docs](http://127.0.0.1:8000/docs).

## API examples

Use the Python client below in a second shell configured with the same reader and admin keys to ingest two filings, search one and request the annual comparison. Each successful ingestion returns a revision. Inspect the response status before presenting an answer.

```python
import os
import httpx

def post(path, payload, role="READER"):
    token = os.environ[f"FINRAG_{role}_KEY"]
    response = httpx.post(
        f"http://127.0.0.1:8000/{path}",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
        timeout=1800,
    )
    response.raise_for_status()
    return response.json()

for year in (2024, 2025):
    print(post("ingest", {"ticker": "MSFT", "year": year}, "ADMIN")["revision"])

hits = post("search", {
    "query": "Revenue and operating margin", "ticker": "MSFT", "year": 2025, "top_k": 3
})
for hit in hits["chunks"]:
    print(hit["text"], hit["link_scope"], hit["url"], hit["locator"])

result = post("query", {
    "query": "Revenue growth", "ticker": "MSFT", "fiscal_years": [2024, 2025]
})
if result["status"] == "verified":
    print(result["answer"])
    for item in result["evidence"]:
        print(item["statement"], item["row"], item["url"])
else:
    print(result["status"], result["reason"])
```

| Route | Access | Behavior |
|---|---|---|
| `GET /health` | Public | Process liveness |
| `GET /ready` | Public | 503 until a validated snapshot is active |
| `POST /ingest` | Admin | Select and index one original 10-K |
| `POST /search` | Reader | Return passages for one issuer and year, optionally reranked |
| `POST /query` | Reader | Return a supported numerical result or a reason for withholding it |
| `POST /query/stream` | Reader | Send progress, a completed result or error, then done via SSE |

Use `year` or `fiscal_year` for one period and `fiscal_years` in ascending order for a comparison. Optional `as_of` uses an ISO calendar date. An EPS question must specify basic or diluted. A `clarify` response requests missing input, `abstain` indicates unsupported or unavailable evidence, and `needs_review` requires human attention. Treat HTTP and stream errors as unavailable answers.

## Operations and limitations

This is a breaking change from the original hybrid RAG prototype. Rebuild old indexes from original documents in a new directory. Legacy Qdrant, pickle, generation and cache routes are incompatible. Changing the embedding model or parser revision requires a fresh index.

Keep a private backup of the SQLite database and a record of known-good revisions. With the service stopped, `Store(directory).restore(revision)` revalidates and activates a prior snapshot. `deactivate(ticker, year)` removes it from active search and retains history. Both operations are in [finrag/store.py](finrag/store.py).

The current deployment has two shared roles for a single trust domain. Indexes are rebuilt in memory during search. There is no tenant isolation, analyst review queue, guaranteed throughput or independent financial certification. The regression set covers four specific filings. Unsupported layouts and questions may be declined. Review the [release gates](VERIFICATION.md) before exposing the service to customers.

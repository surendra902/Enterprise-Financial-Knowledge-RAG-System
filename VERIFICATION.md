# Verification record · 22 December 2026

**The four original filings passed the technical evidence checks. Independent financial review remains open.** This record covers an internal research pilot. It makes no claims about broader accuracy, customer readiness or investment suitability.

[20 original citations](verification/ORIGINALS.md) · [Arithmetic review](verification/FINANCIAL_REVIEW.md) · [Reproduction runbook](verification/README.md) · [Source hashes, contexts and locators](verification/originals.json)

## Original 10-K replay

The authenticated ingestion route retrieved SEC submissions metadata and full original inline HTML using a declared SEC contact. Project files and API credentials stayed local. The app verified fiscal focus, issuer, form and period before indexing each document with local BGE embeddings, BM25 and Qdrant. A fresh app instance reopened the database and passed readiness and bounded search checks with and without MiniLM.

| Filing | Delivered bytes | Search passages | Document IDs | Search anchors | Financial facts |
|---|---:|---:|---:|---:|---:|
| [Microsoft FY2024](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/msft-20240630.htm) | 6,861,030 | 2,254 | 2,381 | 692 | 9 |
| [Microsoft FY2025](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm) | 8,158,186 | 2,085 | 2,363 | 686 | 9 |
| [Apple FY2024](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm) | 1,503,899 | 1,246 | 1,453 | 519 | 1 |
| [Alphabet FY2024](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/goog-20241231.htm) | 2,528,463 | 2,156 | 2,265 | 748 | 1 |
| **Total** | **19,051,578** | **7,741** | **8,462** | **2,645** | **20** |

All 20 SEC URLs returned HTTP 200 across the four original documents, four filing detail pages, four cover reports and eight rendered financial statements. The primary documents matched the bytes in the SQLite snapshots on a second download. Hashes refer to the full delivered responses, including any SEC-added scripts.

The original Microsoft FY2024 net income lookup initially failed on an HTML comment preceding another statement. The parser now skips non-element siblings while keeping the statement boundary check. Search indexing preserves the input DOM for reproducible paths. The previous fixture review also corrected three synthetic US GAAP tags without changing any answer.

### API and evidence checks

- **28 of 28** requests matched the [unchanged regression contract](tests/fixtures/acceptance.json) on both regular and streaming endpoints through HTTPX's ASGI transport. The original audit scorer found zero mismatches in the normalized responses. The 20 reported amounts, two derived amounts, four clarification requests and two abstentions match the saved [outputs](verification/responses.json).
- **24 citation occurrences** cover the 20 original facts plus four repeated operands. Each citation matched its original filing, source digest, HTML path, inline ID, row, column, issuer, period, unit, scale, signed result and XBRL concept. A separate XML parse verified the contexts and units. The SEC renderings are another view of the same filings.
- **20 of 20 visible targets** resolved in Chromium. The browser used the exact captured bytes at the original URLs, blocked outside resources and disabled scripts. Every cited financial fragment selected one visible fact in the viewport. Browser and XML document IDs agree. This is a point-in-time check, with no guarantee of future URL availability.
- **7,741 of 7,741** search locations resolved to their stored content. All 2,645 distinct search fragments were present once in their respective documents. For 114 passages the filing supplies no suitable fragment. Those links open the document and include the exact HTML path and word offset in the result. The search checks establish integrity. Retrieval quality needs a separate benchmark.

## Offline engineering suite

Windows, CPython 3.11, CPU PyTorch, local BGE and MiniLM. **122 passed, 0 failed, 0 skipped.** [JUnit results](verification/tests.xml). The [GitHub Actions workflow](https://github.com/surendra902/Enterprise-Financial-Knowledge-RAG-System/actions/workflows/verify.yml?query=branch%3Amain) runs the offline tests and skips the optional local-model test when weights are unavailable. The suite blocks external connections and uses abbreviated fixtures for its API tests. Live SEC verification is a separate run.

| Checks | Count | Coverage |
|---|---:|---|
| Filing identity | 18 | Period, accessions, cutoff, conflicts and amendments |
| Storage | 5 | Atomic replay, parity, interruption, corruption and rollback |
| API and integration | 7 | Roles, ingestion, readiness, restart and output handling |
| Real model smoke | 1 | BGE dimensions and ranking a target row with MiniLM |
| Financial cases | 28 | Amounts, periods, units, references, formulas and SSE |
| Negative cases | 30 | Wrong scales, malformed values, conflicts and invalid outputs |
| Scoring | 11 | Typed scoring, duplicate and missing label checks |
| Financial review | 16 | Recalculation, exact fraction checks and deliberate evidence changes |
| Original markup regressions | 6 | Comments, hidden facts, duplicate IDs, link scope and exact paths |

## Release decision

1. An independent reviewer must still confirm the [20 original facts](verification/ORIGINALS.md) and both calculations. Product review of the six non-answer decisions is pending. The local annotation tool leaves every row pending until a reviewer acts.
2. A broader blinded benchmark, measured retrieval quality, latency, model and dataset rights, and operational security need separate evidence before customer access. No commercial license or external review is implied.
3. This release changes API responses and retires legacy generation, semantic caching, bundled indexes and unlabelled scoring. Use a new private data directory. Search rebuilds both indexes per request. Ingestion is synchronous. There is no deployed identity provider, tenant isolation, persistent review queue or production monitoring.

# Financial evidence and offline verification · 22 December 2026

**All 20 figures matched the original SEC filings. Both calculated answers matched the recomputed results. The commercial pilot remains on hold.** See the [financial review](verification/FINANCIAL_REVIEW.md) for the evidence, arithmetic and remaining checks. The application code remains at revision `2910abe` on `codex/verified-finrag`. No data was published to GitHub.

## Financial review

The online review compared each original 10-K statement with the SEC's rendering of its XBRL. It found three synthetic tag mismatches and no discrepancies in amounts or formulas. The corrected synthetic documents passed the API assertions against the SEC concepts. The [observations](verification/sec_evidence.json) and [register](verification/review.csv) can be checked offline with `python verification/check_financial_evidence.py`. No personal contact details or project files were sent to the SEC.

## Offline engineering tests

- Replayed the original corpus and behavior checks on the untouched audit checkout. Reproduced incorrect year selection, stale sparse records, invalid EPS scaling, uncited output, errors reaching the cache stub and misleading evaluation scores.
- Verified the API boundary first, then the filing selector, atomic search publication, restart and rollback. Tested the real local BGE and MiniLM path before enabling numerical answers. Confirmed the acceptance harness failed on the empty answer path before implementing the facts route.
- Final model-enabled run on Windows with CPython 3.11.15, CPU PyTorch, local BGE and MiniLM. **116 passed, 0 failed, 0 skipped**. The four synthetic annual documents went through authenticated ingestion with BGE, Qdrant and BM25. A separate smoke test scored an identified revenue row with MiniLM. The engineering tests used no generator, semantic answer cache or live SEC access. [Test results](verification/tests.xml)
- Prior checkpoint at `4e35945` used a clean source archive with a separate virtual environment, installed offline from local wheels using `requirements-dev.txt`. The dependency check passed. **99 passed, 1 skipped**. The optional model test was skipped because these model paths and weights were deliberately excluded. Ruff lint and formatting checks passed. GitHub Actions has been configured but was not run remotely.
- Reused the prior audit's [unchanged contract](tests/fixtures/acceptance.json). All 28 requests passed both normal and streaming API checks. The original external audit scorer reported **28 cases, 0 mismatches** on the [normalized outputs](verification/responses.json). The inputs yielded 20 reported figures, two calculations, four clarifications and two abstentions. No answer key is supplied to the application.

| Checks | Count | Main assertions |
|---|---:|---|
| Filing identity | 18 | Both listing orders, late submission, January boundary, four accessions, mock history lookup, cutoff, missing records and amendments |
| Storage | 5 | Atomic replay, removal, source parity, simulated interruption, corruption, rollback and issuer isolation |
| API and integration | 7 | Roles, startup, ingestion, readiness, restart, no raw generation, no partial output |
| Real model smoke | 1 | BGE produced 384 dimensions and MiniLM ranked the intended table row first |
| Financial cases | 28 | Value, period, units, references, formulas, statuses and matching SSE output |
| Negative cases | 30 | Invalid scales, malformed amount, currency, scope, period, conflicts, invalid anchors, incorrect formula and altered output |
| Scoring | 11 | Exact numeric semantics, independent evidence labels, duplicate and missing label checks |
| Financial review | 16 | Offline reconciliation, exact fraction check, changed cells, periods, units, formula inputs, duplicated and missing records |

## Next gate

The original pages were read through public web views. No full primary HTML was available locally. Direct EDGAR transport remains unverified after an earlier HTTP 403. Keep the next phase on hold.

1. Run the parser on the four unmodified primary documents with corresponding submissions metadata. Confirm original context IDs, source hashes, exact URLs, visible cells, actual acceptance times and end-to-end behavior. Verify direct transport separately.
2. Obtain independent financial sign-off on the [20 original cells](verification/review.csv), their links, the inputs and results of both formulas. Recheck the six non-answer decisions with the product owner.
3. Confirm code, dataset and model commercial rights. The former generator is not in the pilot serving path. Complete the blinded benchmark and deployment gates in the market-readiness plan before customer access.

## Migration notes

This is a breaking private-pilot branch. Search returns references through `/search`. The query routes cover only the declared numerical questions. The old generation, cache admin, heuristic table parser and unlabelled evaluation paths are retired here. The original implementation and data remain available at the baseline revision. The local store rebuilds search views per request and ingestion runs synchronously. The initial auth model provides two bearer roles within one deployment. It does not implement end-user identity, multiple tenants, a review queue, a UI, audit exports or production monitoring. No latency, usage or savings claims have been validated.

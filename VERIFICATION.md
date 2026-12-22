# Offline verification · 22 December 2026

**Engineering checkpoint passed on controlled fixtures. The commercial pilot remains on hold.** Reviewed baseline `d80bcd2`, tested application revision `2910abe`, branch `codex/verified-finrag`. The documentation commit adds these notes and the test evidence. No data was published to GitHub.

## What ran

- Replayed the original corpus and behavior checks on the untouched audit checkout. Reproduced incorrect year selection, stale sparse records, invalid EPS scaling, uncited output, errors reaching the cache stub and misleading evaluation scores.
- Verified the API boundary first, then the filing selector, atomic search publication, restart and rollback. Tested the real local BGE and MiniLM path before enabling numerical answers. Confirmed the acceptance harness failed on the empty answer path before implementing the facts route.
- Final model-enabled run on Windows with CPython 3.11.15, CPU PyTorch, local BGE and MiniLM. **100 passed, 0 failed, 0 skipped**. The four synthetic annual documents went through authenticated ingestion with BGE, Qdrant and BM25. A separate smoke test scored an identified revenue row with MiniLM. No generator, semantic answer cache or live SEC access was used. [Test results](verification/tests.xml)
- Clean source archive with a separate virtual environment, installed offline from local wheels using `requirements-dev.txt`. The dependency check passed. **99 passed, 1 skipped**. The optional model test was skipped because these model paths and weights were deliberately excluded. Ruff lint and formatting checks passed. GitHub Actions has been configured but was not run remotely.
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

## Next gate

The accounting values were transcribed into small synthetic inline-XBRL fixtures. The fixture tags, anchors and layout are synthetic. These tests cannot establish compatibility with real filings, broad answer accuracy, live link validity, the EDGAR download path or production performance. A direct SEC request before offline-only verification returned HTTP 403. No personal contact was used. Keep the next gate open until the following checks are complete.

1. Obtain the original four inline HTML documents and corresponding submissions metadata from an authorized source. An offline copy is sufficient for parser testing. Match accessions, CIK, accepted dates, fiscal focus and amendment status. Compare results on the unmodified documents. Keep live transport verification separate.
2. Have an independent financial reviewer verify the [20 original cells](verification/review.csv), both operands and both formulas. Resolve each link in the source and record any exception. Recheck the six non-answer decisions with the product owner.
3. Confirm code, dataset and model commercial rights. The former generator is not in the pilot serving path. Complete the blinded benchmark and deployment gates in the market-readiness plan before customer access.

## Migration notes

This is a breaking private-pilot branch. Search returns references through `/search`. The query routes cover only the declared numerical questions. The old generation, cache admin, heuristic table parser and unlabelled evaluation paths are retired here. The original implementation and data remain available at the baseline revision. The local store rebuilds search views per request and ingestion runs synchronously. The initial auth model provides two bearer roles within one deployment. It does not implement end-user identity, multiple tenants, a review queue, a UI, audit exports or production monitoring. No latency, usage or savings claims have been validated.

# Financial evidence review · 22 December 2026

**20 of 20 reported figures reconciled. Both calculations agree.** The original acceptance values did not require edits. Three synthetic cells needed different US GAAP tags. This is an automated review of the four specified 10-Ks. Independent financial sign-off remains pending.

## Original filings

The issuer links open the original Item 8 filings. The date links open EDGAR filing details. The last column links to the SEC rendering of the same filing's XBRL, with printed page numbers from the original. The two views share one source.

| Original 10-K | Period end | Filed | SEC cover and rendered statements |
|---|---|---|---|
| [Microsoft FY2024](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/msft-20240630.htm) | 2024-06-30 | [2024-07-30](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/0000950170-24-087843-index.htm) | [Cover](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/R1.htm) · [Income p. 56](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/R2.htm) · [Balance p. 58](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/R4.htm) · [Cash flows p. 59](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/R6.htm) |
| [Microsoft FY2025](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm) | 2025-06-30 | [2025-07-30](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/0000950170-25-100235-index.htm) | [Cover](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R1.htm) · [Income p. 50](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R2.htm) · [Balance p. 52](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R4.htm) · [Cash flows p. 53](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R6.htm) |
| [Apple FY2024](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm) | 2024-09-28 | [2024-11-01](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/0000320193-24-000123-index.htm) | [Cover](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/R1.htm) · [Operations p. 29](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/R3.htm) |
| [Alphabet FY2024](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/goog-20241231.htm) | 2024-12-31 | [2025-02-05](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/0001652044-25-000014-index.htm) | [Cover](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/R1.htm) · [Income p. 53](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/R5.htm) |

I matched ticker, CIK, accession, filing date, primary document, fiscal focus, period end, form and amendment status using the filing details and cover. [Alphabet’s index](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/0001652044-25-000014-index.htm) shows acceptance on February 4 and filing on February 5, 2025. Its report is for FY2024. The annual column is last in Alphabet's original and first in its XBRL rendering. For Microsoft and Apple, the target period is first in both views. All nine FY2024 Microsoft amounts also agree with the adjacent comparative column in FY2025. The FY2024 10-K supplies the FY2024 evidence.

## Reconciliation

All figures are in USD millions except earnings per share in USD. Parentheses denote cash spent. Assets are measured at June 30. The other Microsoft figures cover the year ending on that date. [The review register](review.csv) records each original cell, page, source links, unit, signed result, concept and review status.

| Microsoft | FY2024 | FY2025 | Arithmetic check |
|---|---:|---:|---|
| Revenue | 245,122 | 281,724 | Product plus service and other sales |
| Cost of revenue | 74,114 | 87,831 | Sum of the corresponding costs |
| Operating income | 109,433 | 128,528 | Gross margin less research, sales and administrative expenses |
| Net income | 88,136 | 101,832 | Operating income plus signed other income less taxes |
| Basic EPS | 11.86 | 13.70 | Net income divided by 7,431 and 7,433 million shares |
| Diluted EPS | 11.80 | 13.64 | Net income divided by 7,469 and 7,465 million shares |
| Assets | 512,163 | 619,003 | Liabilities plus equity |
| Cash from operations | 118,548 | 136,162 | Cash change less signed financing, investing and exchange effects |
| Property and equipment additions | (44,477) | (64,551) | Investing cash flow less its other five signed components |

The EPS checks round to cents using displayed weighted average shares. The cash-flow statement contains two other-net rows. The asset purchases calculation uses the investing row, (1,298) in 2024 and 2,317 in 2025. I also summed net income and all operating adjustments in each original cash-flow statement and obtained the same operating cash flows.

- [Apple FY2024, p. 29](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/aapl-20240928.htm) shows 294,866 of products plus 96,169 of services, giving **391,035** in net sales. Cost of sales plus gross margin gives the same result.
- [Alphabet FY2024, pp. 53 and 64](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/goog-20241231.htm) shows 304,930 of Google Services, 43,229 of Cloud, 1,648 of Other Bets and 211 of hedging gains. They sum to **350,018** in revenue. Operating income plus expenses gives the same result.

## Calculations

1. Microsoft revenue growth from [FY2024](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/R2.htm) to [FY2025](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R2.htm) equals `100 × (281,724 − 245,122) ÷ 245,122 = 14.9321562324…%`. Rounding half up once to two decimal places gives **14.93%**.
2. [Microsoft FY2025 cash flows](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R6.htm) give `136,162 − abs(−64,551) = 71,611` million, or **$71.611 billion**. This is the project's derived cash flow measure. The 10-K reports both operands.

## What changed and what remains

The [FY2024](https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/R2.htm) and [FY2025](https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/R2.htm) Microsoft cost rows use `CostOfGoodsAndServicesSold`. The [Alphabet revenue row](https://www.sec.gov/Archives/edgar/data/1652044/000165204425000014/R5.htm) uses `RevenueFromContractWithCustomerExcludingAssessedTax`. The synthetic samples previously used `CostOfRevenue` and `Revenues`. The API evidence assertion failed on exactly those three cells before the sample corrections. The parser already accepted the filed concepts. That correction was confined to the synthetic samples. A later parser fix handles comments in the original document. The answer key remains unchanged.

Before ingestion, no complete primary HTML was found in the project, its history, the audit copy, the downloaded project archive or the wider local search. The scan checked likely filenames, document headers and ZIP member names. It excluded private stores, links and online-only placeholders. One directory and 17 archives were unreadable. The old search index contains fragments, and the test databases contain synthetic data.

[Saved SEC observations](sec_evidence.json) preserve selected values, auxiliary operands and source locations. Run `python verification/check_financial_evidence.py` from the project root to compare these with the [contract](../tests/fixtures/acceptance.json), [API outputs](responses.json) and [review register](review.csv) offline. The checker recomputes the amounts without calling the service. The tests also check formula inputs, sign, precision, evidence order and mismatches.

A subsequent [original-document replay](ORIGINALS.md) passed direct EDGAR ingestion and verified all 20 financial anchors using the original bytes and Chromium. The synthetic documents still have local identifiers, layout and mock request times. A separate reviewer still needs to sign off on the figures, links and calculations before the next phase.

# June 2025 source check (development only)

Two independent reviewers examined issuer and exchange filings. The architect additionally checked the rendered pages linked below. These four manually source-checked reference values are for checking extraction. They are not a tested runtime result, a corpus import or an annotated test set.

All values are consolidated Ind AS, for the three months ended 30 June 2025, in INR crore.

| Issuer | Revenue from operations | Profit attributable to owners of the parent | Primary reference |
| --- | ---: | ---: | --- |
| TCS | 63,437 | 12,760 | [Consolidated interim P&L, physical PDF page 2](https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2025-26/q1/IND%20AS/Consolidated.pdf#page=2) |
| INFY | 42,279 | 6,921 | [Consolidated audited results, physical PDF page 13](https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q1/documents/q1-fy26-financial-results-auditorsreports.pdf#page=13) |

Both use the first numeric column. The profit row sits under the profit-attribution heading. TCS total profit is 12,819, including 59 in non-controlling interests. INFY corresponding values are 6,924 and 3. The repeated owner row under comprehensive income is a different metric. TCS's Ind AS accounting basis is stated on PDF page 8; INFY states it directly on page 13.

Independent corroboration: [TCS exchange filing, page 8](https://www.tcs.com/content/dam/tcs/pdf/discover-tcs/investor-relations/corporate-actions/2025-26/financial-results-qe-jun-30-2025.pdf#page=8) and [Infosys NSE board outcome, page 17](https://nsearchives.nseindia.com/corporate/Infosys_23072025153626_Outcome23072025.pdf#page=17).

## Availability and rights

- TCS's statement is dated 10 July 2025. INFY's results were approved 23 July 2025. Signing or approval does not establish the dissemination time of the exact file. Alternative public releases corroborate the amounts but cannot date these particular bytes. Both profile publication fields are null.
- [TCS website terms](https://www.tcs.com/who-we-are/legal/legal-disclaimer) describe personal, non-commercial viewing/download. [Infosys terms](https://www.infosys.com/terms-of-use.html) restrict reproduction and transfer of materials. Permission for corpus redistribution, bulk scraping or commercial document retention has not been confirmed. Use authorized local inputs only. No publisher documents are in Git.
- Direct HTTP downloads originally returned 403. The user subsequently supplied both original PDFs, enabling the exact-file verification below. The files match the issuer page content inspected earlier; direct retrieval of identical bytes from the official server remains unverified. Never substitute reference values for missing extracted evidence.
- Review templates contain the independently checked source values, canonical anchor labels and placeholders for the local exact-file hash and reviewer identity. A human must check the exact document bytes and anchors and fill those fields. Never approve a synthetic or modified document as a financial filing.

Exclude these filings and derived questions from the sealed final benchmark.

## Exact-file validation (24 December 2026)

Two independent reviewers used `sha256sum` and `pdftotext -layout` on the user-supplied PDFs without using the ingestion parser. The page, reporting period, accounting basis, amount and parent headings agreed with the prior official-source checks and the PDFPlumber extraction.

| Source file | Pages | SHA-256 |
| --- | ---: | --- |
| Consolidated.pdf | 52 | `abcb3a799b4c6d5fb8f8e4493171399feeb731229488a9d5cc0e938d98ff2726` |
| q1-fy26-financial-results-auditorsreports.pdf | 19 | `b8408ec20269ffde30e564b4d117eca1a48d6b8062a4ce39669cde8fefcfadaf` |

The CLI then extracted all four values and exact page/column anchors, without changing the parser. The regression tested review against the independently checked templates, hash-based deduplication, immutable timing, source-backed Markdown and abstention for unverified or public-history queries. It recorded no extra copy of the PDFs and used only a disposable research catalogue. All 17 tests passed in 8.645 seconds on the execution environment, including synthetic tests. This small development check provides no evidence of general retrieval performance or model accuracy.

Local test receipts reflect registration on 24 December 2026 IST. The historical publication instant of each exact version remains unknown. These checks do not establish rights beyond the user-provided private validation scope or replace actual local operator review. No source PDFs, production catalogue or private attestations have been committed.

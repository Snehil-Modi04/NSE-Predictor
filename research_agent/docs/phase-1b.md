# Phase 1B — quarter coverage and versioned evidence

The Phase 1A branch was still unmerged when this work started. Phase 1B is based on its validated commit fda0a43, so merging this branch will include both phases. Nothing under the predictor is modified.

## Actual verified coverage

Eight fixed development quarter ends from September 2023 through June 2025. Two metrics × two issuers × eight quarters = 32 slots. The original files disclose three distinct quarter ends, with different issuer coverage.

| Quarter ending | TCS revenue / owners profit | INFY revenue / owners profit |
| --- | --- | --- |
| 2023-09-30 | missing | missing |
| 2023-12-31 | missing | missing |
| 2024-03-31 | missing | missing |
| 2024-06-30 | 62,613 / 12,040 | 39,315 / 6,368 |
| 2024-09-30 | missing | missing |
| 2024-12-31 | missing | missing |
| 2025-03-31 | missing | 40,925 / 7,033 |
| 2025-06-30 | 63,437 / 12,760 | 42,279 / 6,921 |

All figures are INR crore, consolidated Ind AS, discrete reported quarters. Distinct source-checked cells increased from four to ten. This is 31.25% coverage of the requested 32 cells, not an accuracy benchmark. Each value is sourced from the June 2025 filing, [TCS page 2](https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2025-26/q1/IND%20AS/Consolidated.pdf#page=2) or [INFY page 13](https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q1/documents/q1-fy26-financial-results-auditorsreports.pdf#page=13). Independent pdftotext checks found all comparative values without using the parser. The INFY annual column (same March 2025 date) is excluded by duration. Comparative values have the *filing's* registration clock, not the prior quarter's end. The original filing can be imported as a separate version when available.

## Local use and backwards compatibility

From research_agent activate the Phase 1A virtual environment. Use a fresh private catalogue for the expanded pilot if those documents were already registered in a Phase 1A catalogue. Existing primary-only records remain readable without mutating them. New parser version and coverage are intentionally not silently merged with a different registration of the same bytes.

```bash
python -m nse_research --data-dir "$HOME/.local/share/nse-research-agent-1b" ingest TCS "$HOME/Downloads/Consolidated.pdf" --all-quarters --authorization "REPLACE with actual permitted use"
python -m nse_research --data-dir "$HOME/.local/share/nse-research-agent-1b" ingest INFY "$HOME/Downloads/q1-fy26-financial-results-auditorsreports.pdf" --all-quarters --authorization "REPLACE with actual permitted use"
```

Copy [TCS comparative review](review_templates/TCS-quarters.json) and [INFY comparative review](review_templates/INFY-quarters.json) to private paths, check the exact PDFs independently, fill document_id, sha256 and reviewer. Use the same catalogue and review commands as before with these attestations. An example:

```bash
python -m nse_research --data-dir "$HOME/.local/share/nse-research-agent-1b" compare --quarters 8 --format markdown
```

Default compare remains a one-quarter June 2025 report. JSON output validates against v0.1, and IDs include the reporting period for non-pilot-date cells. Raw PDFs remain outside Git; no extra copy by default.

## Additional reviewed layouts

A local operator can pass --profile FILE.json to ingest. The profile must be checked against the exact authorized PDF. Example shape based on the two already verified layouts is available in [example profile](profile-example.json). The system restricts issuer, official HTTPS host/path, title/parent/owner row family, bounded page locators, geometry and recognized quarter/year/cumulative headers. It validates every column before taking values and excludes annual/cumulative columns. A new table title family or layout that fails verification needs a new reviewed adapter. No automated downloads, OCR or arbitrary URL tools. New profiles require independent review and regression. Parser versions, shape and source URL are recorded. Same hash with different coverage, payload, profile-sensitive source or parser version fails closed instead of replacing registered evidence.

Candidate official sources for missing coverage: FY25 Q2, Q3, Q4 consolidated results from [TCS financial statements](https://www.tcs.com/investor-relations/financial-statements) and Infosys [Q2](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q2/ind-as.html), [Q3](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q3/ind-as.html), [Q4](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q4.html). These are source leads, not imported data. Obtain authorized original quarterly results with comparatives; verify page layouts and source-specific permissions. Some Q4 statements disclose annual totals only; use the exchange quarterly results in that case and validate a new layout family if required.

## Revisions and timing

A later comparative is not automatically a correction. If reviewed values disagree and no approved correction relationship exists, report conflict. The narrow correction workflow accepts a replacement with the same registered source URL, issuer and covered slot set:

- Register the replacement with --supersedes ORIGINAL_DOCUMENT_ID and the same coverage/profile. Prior must exist, be reviewed and unrevoked. The new document has its own bytes, receipt and review time.
- Its review must include supersedes and correction_proof as an object with url, sha256, issuer, predecessor_sha256, replacement_sha256, slots (sorted candidate keys), and physical page. Pass the independently checked actual correction notice PDF with --correction-notice PATH. URL must be an official issuer or exchange host; hash, exact predecessor/successor identity, slots and page are verified structurally. The reviewer must independently verify that the official notice explicitly corrects the specified earlier numbers. No LLM or URL heuristic certifies that statement. Notice content is not copied. Claims include notice URL, page and digest in the cell note and the predecessor ID in document metadata.
- Pending corrections conservatively block affected slots. A reviewed successor supersedes its predecessor only at its review time. Conflicting branches stay disputed. Revoking a reviewed correction does not restore its known-superseded predecessor after that cutoff. Rights revocation immediately masks underlying evidence even for older cutoffs and can alter old results. Corrections with different URLs/scope need a separately reviewed extension.
- Linux/macOS directory flock serializes supported catalogue reads and mutations, preventing a cutoff reader from missing an in-flight registration/review stamped before the cutoff. This assumes coordinated CLI access and a reliable system clock. Direct SQLite writes bypass this interface.

Exact public release evidence remains absent; public-history mode abstains. The implementation deliberately keeps observed-history registration and review clocks. No 2024 or 2025 retrospective observed availability may be inferred from a report registered in December 2026.

## Validation limitations

The two exact supplied files pass the multi-quarter integration test, including repeat import, all 10 checked cells and 22 honest gaps, no annual values, source links, cutoff replay, no retained blobs and public abstention. Correction flows, additional profile family and lock semantics are tested with synthetic inputs only. No genuine corrected filing or notice was supplied. No publisher files or production approvals are committed. Full 8-quarter coverage remains pending additional source files. No benchmark or predictor changes.

# Evidence and accounting policy v0.1

## What the pilot measures

Use TCS and INFY, consolidated Ind AS, INR crore and discrete three-month periods. Resolve a rolling request to the latest eight consecutive quarter ends with a common reporting endpoint available by the cutoff. Show the endpoint and any newer unmatched issuer quarter. Preserve internal gaps. If the user specifies dates, never shift the window. Start with a single quarter before expanding.

| Metric | Allowed interpretation | Common trap |
| --- | --- | --- |
| revenue_operations | Revenue from operations | Total income includes other items |
| profit_owners | Profit for the period attributable to owners of the parent | Total profit includes non-controlling interests. Comprehensive income is another measure |
| operating_margin_reported | Issuer-disclosed operating margin in percent with its definition and basis | Never relabel EBIT / sales, EBITDA margin or an adjusted margin as the same series |

For the first two metrics require the consolidated statement with matching basis. Keep any other scope, basis or duration as a distractor or separate evidence. For issuer-defined margins, show definitions side by side. Suppress cross-issuer differences unless equivalence is reviewed. An IFRS-only figure cannot silently populate the Ind AS series. A missing audited mapping remains a gap. Store management commentary as attributed text with its own source and clock.

### Development-only source checks

The June 2025 [TCS consolidated statement](https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2025-26/q1/IND%20AS/Consolidated.pdf) repeats the shareholder label under profit, other comprehensive income and total comprehensive income. The [Infosys filing](https://www.infosys.com/investors/reports-filings/quarterly-results/2025-2026/q1/documents/q1-fy26-financial-results-auditorsreports.pdf) repeats the owners label and places quarterly and annual columns together. Capture the parent heading, row, entire period column, currency, scale, scope and one-based PDF page together. Include these material variants in development tests. Neither document qualifies for the frozen set. Publication timestamps and specific file versions still need verification.

## Evidence lifecycle

1. Identify the legal issuer with a stable registry ID and a dated NSE symbol mapping. Verify corporate renames, mergers and reporting calendar. Do not guess the issuer from ticker text alone.
2. Store an immutable document version with official URL, issuer, rights policy, content SHA-256, publication evidence, receipt, parser version and optional superseded version. Retain raw timestamps and original timezone in the ingestion ledger. Deduplicate bytes while preserving each source and provenance. A changed file under the same URL is a new version. Never overwrite a historical record.
3. Store evidence per page, table and cell, with original label path, column, text, unit and normalized value. Preserve footnotes and restatement markers. Only reviewed facts enter arithmetic. A hash identifies bytes, without establishing authenticity or publication time.
4. Apply permissions and time eligibility before retrieval, indexing a historical slice, joining, revision selection, document frequency calculation, deduplication or reranking. An ineligible document cannot affect earlier ranking statistics. Pin the eligible manifest, reviewer policy and index version.
5. Distinguish duplicate publications, different definitions and genuine same-key conflicts. Keep both sides. Prefer a documented superseding correction only from its own availability onward. If no authoritative reconciliation exists, cite both versions and withhold a single value. No majority vote.

### Exact cutoff rules

All requests require an offset-aware instant. Compare in UTC, display Asia/Kolkata. Reject ambiguous local times. A reporting period end, signature date or current URL modification time cannot establish release.

- **Public history** requires verified evidence for the exact version's release instant. If only a verified publication date is available, use the next local midnight as a conservative upper bound, label it and retain precision. Unknown public time is ineligible. A later download may support a historical public fact only when the earlier published version can be identified.
- **Observed history** requires a trusted first receipt. Use the later of receipt and any verified public availability bound. If publication is unknown, receipt alone permits an observation claim. Never backdate local observation.
- Corrections, comparative-period restatements, transcripts and revised macro series follow their own clocks. Never attach a later revised value to the original release. A live website without archived versions cannot establish an old value.

## Calculation rules

Use Decimal from strings, at least 28 digits of precision and half-even rounding once at display. Preserve raw units and precision. Divide INR by 10,000,000, lakh by 100 and million by 10 to normalize to crore. Never mix currencies or annual and quarterly values. Blank, dash and unavailable are not zero. Reject nonfinite values and ambiguous signs.

| Operation | Ordered operands | Output |
| --- | --- | --- |
| difference | left, right with compatible definitions | left minus right in the common unit |
| growth_pct | current, prior positive base for the same issuer and metric | 100 × (current / prior − 1). Require adjacent quarters for QoQ and four quarters apart for YoY |
| change_pp | two compatible margins measured in percent | left minus right in percentage points |

Withhold growth for missing, zero or negative bases and give the absolute change when supported. Eight quarters support seven adjacent and four year-over-year comparisons per complete series. An eighth YoY comparison needs more history. Prefer a directly disclosed Q4. Annual minus nine months is deferred until both additive flows, matching scope, identical restatement basis and both citations can be represented. Never subtract percentages to manufacture a quarter.

Only factual or computed numeric claims are in the initial answer contract. Render numbers from typed references. Each computed result must point to its complete ordered input list. Later commentary must have a separate reviewed claim type. Unavailable, disputed or incomparable cells cannot enter calculations. Do not give a causal explanation from a price change and a headline.

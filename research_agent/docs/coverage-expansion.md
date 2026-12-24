# Evidence expansion checkpoint (not ingested)

The first mandatory coverage increment is closing the existing eight-quarter
window for TCS/INFY, rather than adding unverified 15–25-issuer snapshots.
The current exact-file development corpus still has 10 of 32 verified
company/quarter/metric slots; 22 are explicit gaps.

Candidate issuer-hosted documents identified from the official investor
relations sites. These are source discovery pointers, not approved evidence.
Download only if permitted for private study; don't commit PDFs to the
repository. Preserve exact bytes and use names that distinguish periods.

| Issuer | Target filing | Candidate source |
|---|---|---|
| TCS | Sep 2024 | [Consolidated Ind AS quarterly statements](https://www.tcs.com/content/dam/tcs/investor-relations/financial-statements/2024-25/q2/IND%20AS/Consolidated.pdf) |
| TCS | Dec 2024 | [Integrated financial filing](https://www.tcs.com/content/dam/tcs/pdf/discover-tcs/investor-relations/corporate-actions/2024-25/q3fy25-integrated-filing-financials.pdf) |
| TCS | Mar 2025 | [Financial results](https://www.tcs.com/content/dam/tcs/pdf/discover-tcs/investor-relations/corporate-actions/2024-25/financial-results-quarter-ended-mar-31-2025.pdf) |
| Infosys | Sep 2024 | [Financial results and auditors' report](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q2/documents/q2-and-h1-fy25-financial-results-auditorsreports.pdf) |
| Infosys | Dec 2024 | [Financial results and auditors' report](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q3/documents/q3-and-9m-fy25-financial-results-auditorsreports.pdf) |
| Infosys | Mar 2025 | [Financial results and auditors' report](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q4/documents/q4-and-12m-fy25-financial-results-auditorsreports.pdf) |

Fallback source navigation: [TCS financial statements](https://www.tcs.com/investor-relations/financial-statements) and [Infosys investor results](https://www.infosys.com/investors/reports-filings/quarterly-results/2024-2025/q3.html).
No actual bytes for the six candidates were received or reviewed in this checkpoint.

Acceptance for new documents: exact binary and SHA-256; independent
review of issue, discrete-quarter labels, consolidated Ind AS and INR crore;
page and row coordinates; independently checked values; immutable review;
conflicts and missing rows disclosed; exact-file parser tests. Some TCS
candidate filings use a different official URL family and table heading and
will require a *reviewed* new parser profile, not loosening guards or guessing
geometry. Corporate-public availability remains unproven without exact-version
publication evidence. Preserve the original frozen development benchmark and
make a separately versioned expanded benchmark.

Only after closing this window and demonstrating safe new-layout onboarding
should the agent broaden company/metric coverage. The Phase 1C secondary
provider pilot remains independent. No secondary data are promoted to verified
filing facts, and no predictor changes are proposed.

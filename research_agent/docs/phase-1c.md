# Phase 1C — Source discovery and cross-sector coverage engineering

## Outcome

The official NSE equity-list CSV was reachable on the operator's Mac (2,663 rows: EQ 2,459, BE 171, BZ 33). Financial results API requests timed out or failed at HTTP/2, an NSE corporate PDF request failed at HTTP/2, the BSE URL returned an application shell, and a direct TCS PDF request returned an HTML 403. These are operator observations, not tests repeated in this environment. Do not bypass access restrictions. A listing registry is neither the financial filings corpus nor historical index membership.

The registry parser now retains EQ, BE and BZ, normalizes whitespace, validates ISIN check digits and refuses ambiguous identifiers. An offline manifest binder prespecifies 50 symbols in ten broad economic buckets (five per bucket), resolves the exchange ISIN from the exact current registry bytes, and fails closed when a planned symbol cannot be resolved as EQ. It records registry SHA-256 and series counts. Buckets are purposive research labels, not official exchange sector classification. No claims of representativeness, market-cap stratification, historical membership, or actual roster verification have been made.

## Source policy

- Verified official evidence remains the separate Phase 1B catalogue. Secondary data never enters that catalogue, forecast features, rankings, citation retrieval, or any historical public-time query.
- A reachable secondary endpoint does not establish permission, accuracy, identity, consolidated/standalone scope, period semantics or publication vintage. The optional runner requires actual documented authorization for automated retrieval and local retention before use; an attestation flag is not a license. Review both provider and underlying data rights. If no permission, do not run.
- The harness uses the operator-tested yfinance version, 1.2.0, in a separate virtual environment. No automated live retrieval or redistribution was performed here. The earlier five-company connectivity diagnostic is not the 50-company pilot.
- Official filing discovery and rights-approved acquisition remain open. The offline URL allowlist helper only validates metadata and does not fetch URLs or establish authenticity. Continue to accept authorized local originals through the Phase 1B workflow; extend reviewed layouts with independent exact-byte checks.

## Validation and gate

The new tests simulate all fifty companies and deliberately missing metrics, partial provider failures, rate limits, retries, invalid identities and storage boundaries. This validates the mechanics, not the financial accuracy or availability of real providers. The two exact original PDFs remain the only independently checked official source material. For details of the live pilot and an offline manifest command, see [secondary pilot](secondary-pilot.md).

Phase 1C engineering checkpoint is suitable for review. Phase 1 corpus acceptance remains open: authorized verified cross-sector financial documents, exact-version publication times, independent source checks, measured real coverage, and genuine corrections. A frozen small official development corpus can support Phase 2 engineering, but cannot substitute for the planned cross-sector final evaluation.

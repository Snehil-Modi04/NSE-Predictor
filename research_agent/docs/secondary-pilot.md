# Secondary financial coverage pilot

## Before running

The operator previously confirmed access to yfinance 1.2.0 on their Mac. For TCS June 2025 two selected values matched official results (Operating Revenue and Net Income Common Stockholders). The equivalent Infosys values were unavailable; the provider reported USD financial currency. Some cash-flow statements were empty in a five-company probe. This is a small diagnostic, not a source-wide accuracy result. There are no live 50-company results. Native metric labels and values are preserved; Total Revenue, Operating Revenue, and Net Income Common Stockholders are separate metrics. Financial currency is provider metadata, not independently verified statement-level unit information.

The runner is optional, isolated, and must remain disabled until the operator has a documented basis allowing both automated access and retention of these data. Do not enter passwords/API keys into the authorization field, bypass rate limits, or publish the local snapshots. Review the [Yahoo India terms](https://legal.yahoo.com/in/en/yahoo/terms/otos/index.html) and [additional Indian terms](https://legal.yahoo.com/in/en/yahoo/terms/additionalterms/index.html) plus any applicable data-provider license. No recommendation to purchase a subscription is implied.

## 1. Prepare the fixed sample offline

From the repository's research_agent directory (the Mac's previously downloaded registry can be reused):

```bash
python3 -m tools.secondary_benchmark prepare --registry /tmp/nse_equities.csv > /tmp/nse_research_pilot_manifest.json
```

The exact 50 symbols and ten economic buckets are frozen in `nse_research/pilot.py`. If the local registry has changed or a symbol is absent/non-EQ, preparation fails and lists unresolved symbols; do not replace them based on observed provider coverage. A revised roster needs a new prespecified sample version. Preserve the registry bytes and manifest together. These are current EQ companies selected purposively, rather than a random sample of all 2,663 NSE securities or an as-of-2025 universe.

## 2. Optional live coverage run — only if rights are confirmed

Use a separate environment (Python 3.11/3.12 recommended; the operator's earlier diagnostic used 3.9). The default private storage is ~/.local/share/nse-research-secondary, outside the repository and the verified catalogue.

```bash
python3 -m venv ~/.venvs/nse-research-secondary
source ~/.venvs/nse-research-secondary/bin/activate
python -m pip install -r requirements-secondary.txt
```

If automated access and persistent storage are genuinely authorized, supply a non-secret description of that basis. The following example intentionally supplies no authorization. Set the variable ONLY after confirming rights.

```bash
python -m tools.secondary_benchmark run \
  --registry /tmp/nse_equities.csv \
  --manifest /tmp/nse_research_pilot_manifest.json \
  --authorization "${NSE_SECONDARY_AUTHORIZATION:-}" \
  --end 2025-06-30 \
  > /tmp/nse_research_coverage.json
```

An eight-quarter window ending June 2025 matches the original official comparison. Modern provider quarterly histories may not go back that far; a recent window is a separate run, not a substitute for the old window. Use a different end date or an explicit new label to distinguish experiments. Source versions are recorded (the collector locks yfinance 1.2.0; transitive dependencies are not fully locked). One issuer at a time, minimum two-second delay between starts, 60-second default per-issuer timeout (120-second maximum), at most 50 issuer attempts per invocation. The runner stops immediately on a detected rate-limit error or after three successive transport/full-statement collection failures. Stop rather than repeatedly probing blocked services. Interruptions preserve committed attempts; repeat the same command to continue unattempted issuers. Add --retry-failed only when the failure cause is resolved, to retry prior partial/error results. Use --limit 5 for an initial smoke run; the same label/window can then resume the remaining 45. Each new label constitutes a separate observational run.

## 3. Read the report

- `status_counts`: collected, partial, error and unattempted. Collected means the transport/statement checks completed, not independently validated accuracy or complete window coverage.
- `metric_slots`: raw observed availability per exact income-statement label against all 50 × 8 = 400 planned company-quarter slots. Never add the availability counts of different revenue labels. These counts deliberately include unverified values and are not correctness estimates.
- `statement_period_slots`: any populated cell by statement, against the same 400 slots. `sector_summary` retains all five intended issuers per bucket.
- Per-company report keeps missing entire periods, all-null periods, absent labels versus explicit null values, and the provider's currency, errors and digest. Data outside the fixed window does not raise the target-window coverage.
- SQLite stores normalized snapshot content hash and first local receipt, plus append-only attempt observations with source version via the linked snapshot. Content hashes are not upstream raw response hashes or verified timestamps. Replay/resume preserves prior attempts; observation-time changes never establish historical public availability.

Do not use these values as official filings or train the predictor on them. The provider symbol, scope, native currency/unit, period definition, publication/revision history and exact numeric accuracy require independent checks against authorized official records. A release would need stronger source rights verification, robust ingestion isolation and a genuinely validated corpus. The runner does not sandbox the third-party client at OS level; the separate environment and private directory are operational safeguards, not an access-control boundary against a malicious client/local user.

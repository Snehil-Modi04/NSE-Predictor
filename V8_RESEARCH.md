# V8 core overhaul — research foundation

This branch is an incremental implementation, not a recovered copy of the previously described V8 model. Existing ranking and web inference remain unchanged. No new accuracy claims or trained weights are supplied.

New core modules implement timestamp-aware joins, purged splits, consecutive log-return targets, accounting ratios, scenario DCF/reverse DCF, liquidity specialist candidates, validation-only blend selection, reliability metrics, event classification and a causal-window MLP candidate.

## Required next steps before promotion

- Supply point-in-time filings, analyst consensus, international close timestamps, NSE sector membership and announcements. Never backfill using publication dates inferred from fiscal period ends.
- Build separate post-close and pre-open datasets. Preserve the original forecast records.
- Train sector/liquidity and temporal candidates on chronological folds; use adjusted prices and exchange calendar; evaluate consecutive and cumulative direction, price error, rank IC, Brier score and 95% interval coverage.
- Compare on matched dates against frozen main, majority and last-close baselines; require fresh forward data for final claims.
- Wire only validated model artifacts into webapp inference, with versioned model metadata and rollback. Keep valuation separate from three-session forecasts.
- Existing data and model binaries are intentionally excluded from Git. Run tests locally with the existing environment: python -m unittest discover -s tests -p test_core_v8.py

No trading, order execution or buy/sell mechanism is added.

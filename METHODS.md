# Experiment protocol

## Input snapshot

This distribution rebuilds the three splits from the full Indian NSE cash-market panel. Do not silently substitute the older 33-column labelled-only exports. The new files have **38 columns**, with four unadjusted prices in paise and an explicit five-session exit date added. They retain unlabelled observations so a future halt, failed exit or missing return cannot change a previous ranking.

| File | Decision dates including unlabelled rows | Total rows | Observed targets | Screened and labelled |
| --- | --- | ---: | ---: | ---: |
| train | 3 Jan 2005 – 29 Dec 2017 | 4,294,795 | 4,179,260 | 1,312,260 |
| validation | 1 Jan 2018 – 29 Dec 2023 | 2,800,475 | 2,712,715 | 1,176,261 |
| test | 1 Jan 2024 – 26 Oct 2026 | 1,950,438 | 1,885,112 | 896,369 |

The source has 9,045,708 rows. There were 244,803 unavailable five-session targets, including censoring at the end, and 23,818 otherwise available targets removed at outer split boundaries. Such rows carry null outcomes. `data_manifest.json` records file hashes. `verify_data.py` checks train and validation by default. `--include-test` adds a full integrity check after your final evaluation.

One row represents one historical series key on one trading day. `asset` is the retrospective history identifier, `symbol` is the then-recorded ticker and `sid` is a zero-based session ID. None of these is a predictor. The after-close signal assumes entry at the next open and exit at the sixth subsequent exchange open. `y5_bp` is 10,000 times adjusted exit divided by adjusted entry minus 10,000, rounded to the nearest basis point. Exact opening prints are required. Null indicates unknown. The dates and IDs coordinate splits and ranking. `exit_5_date` and `y5_bp` are never input features.

The primary screen uses EQ, excludes likely funds and one-price bars, requires at least ₹10 at close and a trailing 20-session median traded value of at least ₹1 crore. Sixty consecutive daily adjusted changes must be observed without an absolute move above 35% or flagged corporate action requiring review. The screen is a modelling assumption. One transfer experiment trains on a broader EQ population with the complete eight baseline features and no fund hint. That model uses broad-universe ranks in fitting and screened-universe ranks when scoring, so its comparison changes both the sample and the reference distribution.

## Feature study

Daily stock features use centered cross-sectional percentiles with averaged ties. An unobserved stock feature gets the neutral value zero after ranking. Features never use rows from a later day. Market variables are scaled in fractional units because each is constant across stocks on a date. A linear model cannot change a day's relative order by simply adding a shared daily value, while a tree can use that value to condition a split.

| LightGBM variant | Inputs | 2018–20 mean IC |
| --- | --- | ---: |
| lean | 1/5/20/60-session momentum, volatility and liquidity | 0.08584 |
| core | Original eight predictors | 0.08422 |
| price | Core + one-day and 252-day momentum + momentum excluding last week | 0.09266 |
| full | Price + delivery, intraday return, range, close location, gap | 0.10257 |
| context | Full + market breadth and median EQ return | **0.11309** |
| broad | Full fit on the broader training universe | 0.09955 |

The original eight are 5/20/60-session adjusted price momentum, 20-session moving average deviation, volatility, Cutler RSI, relative volume and median turnover. The feature study compares blocks together and cannot attribute a gain to each column individually. None of the ownership fields has a single observation in the training period. VIX covers 40.12% of the screened training rows. Index returns cover about 54%. They were excluded, together with valuation multiples and revised macro levels. The repo and exchange-rate series are available but held out of these experiments because first-publication vintages are unavailable. No event tags enter the pipeline.

- Price fields are raw paise. Intraday return is close/open minus one. The range is (high − low)/open and close location is (close − low)/(high − low), floored to a one-paise denominator.
- Gap estimates the overnight return from the rounded adjusted daily return and the current open/close ratio. Momentum excluding the last week divides the 60-session gross return by its 5-session counterpart and subtracts one.
- `mom*_bp`, `vol20_bp`, `ma20_gap_bp` and `delivery_bp` use basis points. `rsi14_x100` and `rvol20_x100` use 100 times ordinary units. `med20_kinr` is in thousands of rupees. `adv_share_bp` and `eq_median_bp` describe daily observed non-fund EQ moves.
- Stored optional inputs include three index price returns in bp, India VIX in points, Nifty 50 P/E, P/B and yield in percent for the yield only, policy rate in percent, INR per USD and quarterly ownership in bp. Price and feature history may extend across an earlier partition for trailing lookbacks. This is intentional.
- Signals assume final end-of-day bars, breadth and deliverable quantities were received before the next open. In live use, verify that cutoff or lag the affected fields and revalidate.

## Training and selection

1. Fit 11 configurations from `models.py`. They span Ridge, Elastic Net, six LightGBM regression configurations, CatBoost, LambdaRank and a small 32/16 ReLU network trained for eight passes. For the 2011–13, 2014–15 and 2016–17 forward folds, fit on expanding earlier training data. Purge rows whose required exit is on or after each forecast start. `reference/fold_audit.csv` documents all 44 fits, including final training fits. Models use a fixed seed and four CPU threads by default.
2. The regression response is the same-day percentile of future five-session returns among stocks with a valid outcome. Give each day equal total weight in regression. LambdaRank uses one date per query and integer relevance grades 0 to 4. Convert every model's forecasts into within-date percentiles across the entire visible screen, including rows with unknown outcomes.
3. Build every blend on each of 14 predefined pools. Equal averaging uses 1/n. Performance weights are positive parts of the component mean training out-of-fold Rank ICs, normalised to sum to one with equal fallback. Stacking solves day-weighted Ridge on forward prediction ranks and centered response ranks with penalty 0.002 and total sample weight one. Coefficients can be negative. The intercept is common across a date and unnecessary for ranking. No validation or test returns determine those coefficients.
4. Refit base models on 2005–17 only. In 2018–20, select one configuration per method by mean daily Rank IC. Purge outcomes that reach 2021. Compare these four finalists on 2021–23. If the best single beats all ensembles, keep it. If the three ensemble scores span at most 0.001 IC and the stack at least matches the single, prefer stacking. Otherwise choose the highest-scoring ensemble. This run selected stacking outright. No base model or blend is retrained using validation or test observations.
5. Serialize winner weights and hash code, inputs and model files before opening the test partition. The evaluator applies the frozen functions to unseen dates. A clean experiment on the reference inputs has already consumed the 2024–26 holdout. Reusing its results to change features, risk rules or costs would compromise its status as an independent evaluation.

The eight constituents selected are Ridge, Elastic Net, full LightGBM, context LightGBM, broad LightGBM, CatBoost, LambdaRank and MLP. See `reference/frozen.json` for coefficients and per-model features. `reference/weights.csv` lists every trial. Stacking coefficients are regression coefficients, not capital allocations.

## Interpretation and limitations

Daily IC is measured on observed pairs, with zero for a constant forecast and no score if fewer than 20 pairs or all observed returns are equal. Five-day labels overlap. Ten-lag Newey–West intervals are approximate, conditional on the selected model. The reference holdout contains 904,952 screened decisions. Of these, 140 are unlabelled inside the window and 8,443 lack a complete future calendar. The scoring universe includes these names before the missing outcomes are excluded from IC.

The top-20 diagnostic fixes `sid % 5 == 0`, rebalances every fifth market session and ranks by score, breaking ties by asset. It uses equal target weights and accounts for drift before the next rebalance. The cost is a flat basis-point charge on the sum of absolute changes in weights, including initial purchase and final sale. Missing selected outcomes contribute zero. There were none among the test basket's selected positions, while two were missing for each validation finalist. A zero substitution can bias results. The universe series is a gross descriptive mean. The backtest assumes opening fills and excludes detailed taxes, capacity, circuit limits, partial orders, corporate entitlements, and intraperiod risk. Model score and realised portfolio return answer different questions.

The validation and test files were separated at the pipeline level. Historical adjustment factors, security links and fund identification originate from a retrospective snapshot. No complete immutable publication archive is available here. The project cannot certify that every historical input was available in exactly this form on the day. Dividends, some corporate actions and delisting proceeds are incomplete. A genuinely forward test needs daily timestamped data and independently recorded fills.

## Provenance and rebuilding

The supplied split files suffice to train. An optional rebuild from the original 74-column master requires a clean directory without existing split files. Use `python prepare.py /path/to/India_NSE_2005_2026.parquet train validation` for development and append the test file later using `python prepare.py /path/to/India_NSE_2005_2026.parquet test`. The master SHA-256 is `be757a1bbceafdcdabab09937e7d1a63c2d213b1e8967275b6815c3ec3ce7eb9`. Byte-level checks target the included release. Different writers may change file bytes even for equivalent rows. The extraction utility uses PyArrow to decode the master and DuckDB to write date slices. The original combined master is separate to avoid shipping two copies of the market data.

- [NSEDATA4ME](https://github.com/ancap97/NSEDATA4ME), primary history at `fcb37141b8296f3b4b6dcac129064884ecb4ae1d`.
- [NSE official reports](https://www.nseindia.com/all-reports) and [EOD2](https://github.com/BennyThadikaran/eod2_data) for trading calendar and pricing checks. Five sessions were restored from official records.
- [NSE historical membership and shareholding](https://github.com/aditya-jha/nse-historical-membership) for optional holdings.
- [BIS policy rates](https://data.bis.org/topics/CBPOL/BIS%2CWS_CBPOL%2C1.0/D.IN) and [FRED H.10](https://fred.stlouisfed.org/series/DEXINUS) for optional economic fields.

The source archives and data providers have their own terms. No market-data rights are granted here.


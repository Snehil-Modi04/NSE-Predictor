# Closebook v3.3 · Phase 3

**18 December 2026 data snapshot** · Indian cash equities · Experimental forecasts

## What changed

Open **Forecast → What drives these forecasts?** to see company valuation, changes in promoter and institutional holdings, sector performance, market conditions and rank percentile. Select **1D**, **2D** or **3D** for the strongest influences on the estimated chance of a rise. Under **Rankings**, use **At this close** for the short-term forecasts corresponding to a historical daily board.

The new models improved overall directional accuracy by 0.23, 0.04 and 0.04 percentage points across the three horizons. These are small changes on development data. The three-session forecast still trails the simple flat-or-down baseline. Signals remain skewed toward declines, especially on the most recent date. Prediction ranges on the ten-stock check now cover close to their 80% target.

## Same stock, date and horizon in both versions

The two releases were evaluated on the same adjusted outcomes over four rolling periods in 2025–26, covering 770–774 stocks. Each arrow runs from Phase 2 to Phase 3. Dates at the end of each period are excluded if their targets cross the boundary. The fit deployed on 18 December has no later outcomes in this snapshot.

| Sessions | Observations | Direction accuracy | Always flat or down | Mean absolute return error | Interval coverage on ten stocks |
|---|---:|---:|---:|---:|---:|
| 1 | 280,260 | 53.83% → 54.07% | 53.34% | 1.7525% → 1.7531% | 78.86% → 79.36% |
| 2 | 277,570 | 54.05% → 54.09% | 53.67% | 2.5235% → 2.5197% | 79.39% → 80.06% |
| 3 | 274,889 | 54.01% → 54.05% | 54.14% | 3.1128% → 3.1096% | 79.53% → 79.99% |

Direction accuracy uses an up probability above 50%. Flat and declining closes form the other class. The separate ten-stock replay produced only 49.71%, 48.96% and 49.18% direction accuracy. Range coverage and direction accuracy answer different questions.

| Sessions | Share with a signal | Correct calls | Bearish share of calls | Brier score, lower is better |
|---|---:|---:|---:|---:|
| 1 | 38.73% → 35.76% | 57.11% → 57.32% | 72.40% → 73.69% | 0.247212 → 0.247258 |
| 2 | 34.16% → 25.83% | 57.51% → 57.05% | 69.79% → 76.18% | 0.246999 → 0.247265 |
| 3 | 22.35% → 22.28% | 57.69% → 57.68% | 74.36% → 79.20% | 0.247310 → 0.247559 |

A call requires a bullish or bearish label. Its hit rate counts a strict rise or fall as correct. The versions called different subsets. Probability quality measured by the Brier score deteriorated slightly at all horizons. Mean absolute calibration gaps in five-percentage-point bins changed from 1.08 to 1.01, 1.84 to 1.53 and 2.56 to 2.79 percentage points. Bin choice affects these figures.

## Why many forecasts still have no signal

All 2,185 eligible stocks received estimates for each horizon on 18 December. A small predicted change alone cannot trigger a call. Matching price direction and evidence from earlier data are required.

| Sessions | Positive projections | Bullish | Bearish | No clear signal | Too weak | Direction disagreement |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 180 | 73 | 601 | 1,511 | 1,461 | 50 |
| 2 | 134 | 37 | 525 | 1,623 | 1,526 | 97 |
| 3 | 95 | 8 | 527 | 1,650 | 1,594 | 56 |

The latest forecast mix is unusually negative. A shared market move, historical skew correction and up probabilities concentrated below 50% can all move many stocks in the same direction. The system has no daily quota. Use the per-stock breakdown to see which inputs moved the estimate. This single snapshot cannot establish whether the negative forecasts were justified.

## Data and availability

- The supplied historical panel provides promoter, foreign institutional and domestic institutional ownership. The import retained 44,038 dated observations across 2,292 symbols with filing quality codes 1 or 2. Values first enter on an observed session after filing. Changes compare consecutive quarter-ends for the same asset, in percentage points. Missing holdings stay missing. The app expires old disclosures 155 days after quarter-end.
- Company fundamentals cover valuation through P/E, earnings yield and relative P/E. The bundle contains 33 [NSE P/E reports](https://archives.nseindia.com/content/equities/peDetail/PE_181226.csv) from April 2024 through December 2026. There are 64,592 usable positive P/E observations. Older requested reports were unavailable. The model uses the latest available snapshot for up to 45 days. The release has no complete company balance-sheet or earnings-statement feed.
- The original panel supplies India VIX, NIFTY 50, NIFTY 500, NIFTY Bank, NIFTY valuation ratios, RBI repo and INR per USD through 26 October 2026. Repo and FX observation dates are checked. Original publication vintages cannot be certified. Missing later values remain blank. See START_WEB.md for local inputs.
- The next 38 [NSE index reports](https://archives.nseindia.com/content/indices/ind_close_all_18122026.csv) extend market coverage to 18 December. Nine mapped sector categories have index returns on those dates. Before that extension, bank index history and the existing stock baskets provide sector context. A mapped company is not necessarily an official index constituent.
- The app imports 52,717 same-date ranking scores from the frozen reference model for those 38 sessions. New inputs include rank change over five sessions, recent average rank and rank during stress. Later saved boards require a matching model fingerprint. The five-session ranking model, saved boards and tracked estimates remain unchanged.

## Modelling and safeguards

**Inputs and tuning.** The candidate set grew from 155 to 185. The return and uncertainty models can use shared economic and market features. Trial runs with daily shared values also entering the direction classifier produced unstable results, including a 50.62% three-session replay accuracy. The final tuned direction classifier uses stock-specific inputs, valuation, ownership and ranking features. Optuna tested seven LightGBM configurations per horizon on five dates, 105 trials total. The search used fixed training subsamples and earlier tuning outcomes. Winners were refit on the full sampled training window.

**Calibration.** The last 250 pre-deployment sessions allocate 90 to tuning, 60 to calibration and 100 to signal checks. A logistic model combines the two direction scores. Selection compares three intercepts on the calibration window and shrinks the chosen intercept toward a longer-run estimate. If the pair of directional thresholds fails, an archived classifier with the same deployment date can qualify only by passing both directions and lowering validation Brier error. The December model retained the earlier classifier at one and three sessions. It uses the tuned pair at two. This fallback is available only for dates in the archive.

**Price and uncertainty.** The estimate blends the return model with a probability-derived move. The latter uses the distance from 50%, trailing volatility and the local slope of historical return quantiles. Calibration compares weights of 0%, 25%, 50% and 75% by absolute error and rechecks the paired signal cutoffs. The latest fit chose 75% at each horizon. Rolling regimes use a volatility percentile, a standardised 20-session trend and ten-session breadth to distinguish rising, falling, range-bound and stressed conditions. Range calibration blends up to 250 completed errors with same-regime errors once there are at least 60 total and 40 matching observations. Earlier estimates use historical pooled or regime-specific calibration.

**Explanations.** The chart combines native LightGBM TreeSHAP with standardised linear contributions to calibrated up log-odds. The baseline, displayed effects, remaining features and any clipping reconcile to the displayed probability before rounding. The bars explain the model’s output. They cannot establish cause and effect.

## Feature importance and removal checks

The strongest features by mean absolute TreeSHAP in the December candidate direction trees were one-day return rank, one-day stock return and turnover at one session. At two sessions the leading features were one-day rank, one-day return and the ten-session moving average gap. At three sessions they were the ten-session moving average gap, one-day rank and 252-session volatility. The live explanation always uses the active model, including any fallback.

The table reports the change in validation Brier loss after refitting a separate all-feature direction tree without one group. Positive values mean that removing the group increased error. This measures that experimental tree on the pre-deployment check window. It does not measure causal effects or future gains in the deployed ensemble.

| Removed group | 1 session | 2 sessions | 3 sessions |
|---|---:|---:|---:|
| Valuation | −0.000619 | −0.000850 | −0.018444 |
| Ownership | 0.000000 | +0.001690 | +0.000006 |
| Macro | −0.000183 | +0.003519 | +0.004147 |
| Indices | +0.000236 | +0.007626 | +0.007694 |
| Regime | −0.000243 | +0.003709 | +0.004543 |
| Ranking | 0.000000 | +0.000804 | +0.000446 |

The narrower two-session candidate tree also showed small benefits from valuation, ownership and ranking. The full results and per-regime metrics are in `phase3_comparison.json`. Performance is development evidence with overlapping returns, shared market shocks and repeated model comparisons. It provides no untouched confirmation period or profitability estimate.

## Reproduction

From the existing project root, use `python -m unittest discover -s webapp/tests -v` to run the checks. Normal use needs no training. See START_WEB.md for optional refitting. The bundled `walk_forward.json`, `skew_comparison.json` and `evaluation.json` cover this version. PHASE2.md records the earlier release.

To rebuild external inputs in a research copy, run `python webapp/tools/context_seed.py SOURCE_PARQUET` with the original full panel and parent reference model, then `python webapp/tools/fetch_context.py REPORT_DIRECTORY` and `python webapp/tools/compile_context.py REPORT_DIRECTORY`. Archive availability can change. To reproduce the matched comparison, retain the test arrays written by each version’s `tools/train.py` and run `python webapp/tools/phase3_report.py PHASE2_ARRAYS PHASE2_FOLDS PHASE3_ARRAYS`. The task requires matching row identities and adjusted outcomes. The release includes the comparison and fitted models. It omits the large intermediate training arrays and personal database.

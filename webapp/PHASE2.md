# Closebook v3.2 · Phase 2 results

**Snapshot through 18 December 2026** · NSE cash equities · Research replay

The model now checks both directions against their historical base rates, uses share-adjusted data and exposes how often it withholds a signal. The change reduced the bearish share of calls, especially at two and three sessions. It increased coverage while reducing accuracy on the called subset. The model still leans bearish. There is little evidence of a consistent directional advantage over a simple baseline.

## Comparing the same stocks on the same dates

The original forecasts and the new forecasts were matched by symbol, forecast date and horizon. Both were scored against the same corrected outcomes. Each arrow runs from Phase 1 to Phase 2. The comparison excludes unmatched observations. The rows include 770–774 stocks and cover four rolling windows in 2025 and 2026.

| Sessions | Matched pairs | Bearish share of calls | Forecasts with a call | Correct calls | All-direction accuracy |
|---|---:|---:|---:|---:|---:|
| 1 | 279,423 | 74.0% → 72.4% | 37.5% → 38.7% | 57.15% → 57.11% | 53.89% → 53.82% |
| 2 | 276,741 | 91.5% → 69.8% | 15.6% → 34.2% | 58.19% → 57.49% | 53.79% → 54.04% |
| 3 | 274,069 | 95.5% → 74.4% | 9.1% → 22.3% | 58.49% → 57.66% | 53.46% → 54.01% |

A call requires a bullish or bearish label. A correct call requires a strict rise or decline, respectively. The model made different calls in the two versions, so the hit rates describe different subsets. Across all forecasts, direction uses an up probability above 50% and groups flat prices with declines. On the matched sample, mean up probability exceeded actual rises by 1.02, 1.75 and 2.52 percentage points, respectively. The model can overestimate average up probability and still issue more bearish calls when the cutoff and price checks filter the forecasts unevenly.

## Why so many forecasts have no signal

On 18 December 2026, 2,185 equities passed the price and history screens. These counts describe forecasts issued by the latest fit. Outcomes for them are unavailable in this archive.

| Sessions | Upward point estimates | Bullish | Bearish | No clear signal | Probability below required strength | Move and probability disagree |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 337 | 27 | 49 | 2,109 | 1,863 | 246 |
| 2 | 316 | 107 | 462 | 1,616 | 1,074 | 542 |
| 3 | 436 | 10 | 328 | 1,847 | 1,294 | 553 |

The one-session model required at least 54.34% up probability for a bullish call or at most 42.34% for a bearish call, with a matching price direction. A projected gain can therefore appear with “No clear signal.” The app explains each decision under **What drives these forecasts?** The **Model accuracy** tab shows up to 60 completed replays for the selected stock at each horizon.

### What moves the estimate

The estimate includes a historical correction for the difference between median and mean volatility-scaled returns. On the latest date the average one-session projection was nearly flat before that correction. The correction lowered it by 0.128 percentage points on average. It reduced positive one-session projections from 1,052 to 337. This is one source of remaining skew.

Holding the fitted models fixed, removing only this correction raised the share of positive price forecasts across the full replay from 34.1%, 49.9% and 44.2% to 72.8%, 80.8% and 84.3%. Mean absolute return errors rose from 1.752%, 2.524% and 3.113% to 1.761%, 2.540% and 3.134%. The correction remains enabled and the app shows its contribution separately. This check does not measure the effect of retraining without the correction.

## Full rolling evaluation

| Sessions | Observations | Up vs other accuracy | Always flat or down | Return MAE | Unchanged close MAE |
|---|---:|---:|---:|---:|---:|
| 1 | 280,260 | 53.83% | 53.34% | 1.752% | 1.766% |
| 2 | 277,570 | 54.05% | 53.67% | 2.524% | 2.539% |
| 3 | 274,889 | 54.01% | 54.14% | 3.113% | 3.131% |

The third horizon trails the simple directional baseline. On the original ten large stocks, direction accuracy was 48.79%, 48.64% and 48.87%. The 80% target ranges covered 78.86%, 79.39% and 79.53%. This development history includes overlapping outcomes, retrospective ticker selection and shared market shocks. It cannot establish live performance or profitability. Use **Tracked** to evaluate new forecasts.

## Data and fitting

- The audit aligned 3,178,782 source observations. It identified 628 factor changes across 532 symbols through 26 October 2026. All 545 with consecutive observations and a reference return matched within one basis point. The remainder lacked that paired check. This tests consistency with the supplied source.
- Price units change from the effective day forward. Volumes change inversely. The forecast panel masks 6,182 unreliable delivery values, excludes flagged funds and removes 215 observations marked for review or asset changes. NIFTYBEES can supply the index proxy. Forecast outcomes require a complete usable path. The chart and error calculations use comparable units.
- After the adjustment archive ends, the app checks previous closes and quarantines unverified jumps of at least 25%. Eleven jumps were flagged through 18 December. Smaller actions, dividends and ticker changes can still distort results. See START_WEB.md for verified share changes. The five-session ranking model and saved snapshots remain frozen.
- Each horizon uses up to 950 prior sessions. The last 250 supply 90 tuning sessions, 60 for calibration and 100 for testing call thresholds. Training samples up to 100,000 observations from the earlier window. Labels crossing a window boundary are excluded. The final fit selected LightGBM for one and two sessions and CatBoost for three.
- Probability calibration combines logistic regression and LightGBM, anchoring the intercept to the average of the training and pooled tuning/calibration up rates. Candidate cutoffs use a common distance of 3, 4, 5, 6, 8 or 10 percentage points from the training up rate. A bullish cutoff must be at least 52% and a bearish cutoff at most 48%.
- Both sides must qualify at the same distance. Each needs 120 aligned cases over 20 dates, a favourable mean return, a hit rate of at least 51% and a 1.5 percentage point advantage over its direction’s validation base rate. If no pair qualifies, both labels stay off. This happened for the July 2026 three-session fit. The December fit enabled all horizons.

## Verification and reproduction

The bundled app includes the fitted models and data. From the project root, run `python -m unittest discover -s webapp/tests -v` to verify the installation. The full five-session checks need the existing parent project and reference files.

- `quality.json` lists source checks and unresolved later jumps. Rebuild the adjustment file using `python webapp/tools/audit_panel.py SOURCE_PARQUET` only with the original full source and matching panel and rank seed.
- `evaluation.json` contains the ten-stock replay, snapshot and reasons for withheld calls. Regenerate with `python webapp/tools/evaluate_prices.py`.
- `walk_forward.json` and `skew_comparison.json` contain the broader replay and adjustment comparison. A full `python webapp/tools/fit.py` run regenerates them and replaces model files. Use a research copy without local overrides.
- `phase2_comparison.json` preserves the matched comparison. To recreate it, retain both versions’ dated test arrays from `tools/train.py` and run `python webapp/tools/bias_check.py OLD_ARRAY_DIR OLD_FOLD_DIR NEW_ARRAY_DIR`. Both must use the same panel axes. The prior training outputs are separate from this release.

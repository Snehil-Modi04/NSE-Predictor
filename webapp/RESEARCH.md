# Forecast research notes

## What changed

The 155 candidate variables include price and volume windows up to 252 sessions, MACD, RSI, Bollinger positions, delivery, liquidity ranks, market breadth, volatility regimes and peer returns. LightGBM gain screens candidates in each training window with a fixed core retained. The latest horizons use 62, 60 and 64 features. The five-day ranker stays frozen. Only scores from 2024 onward are candidates because 2021–23 informed ranker selection. Scores were checked against the original reference model on 1 January 2024, 10 June 2025 and 26 October 2026.

The market component is a regularized daily regression on equal-weight EQ market changes. The sector model uses pooled excess returns from 19 manually specified baskets. Betas use trailing observations. Unmapped names skip the sector term. These are proxies, not official sector classifications. Stock-specific regression compares Ridge, LightGBM and CatBoost on volatility-scaled residuals. It chooses the lowest tuning MAE and applies shrinkage plus the historical median-minus-mean adjustment on normalized returns. The latest winners are CatBoost, Ridge and Ridge. The result is a point estimate, not a guaranteed median or an executable trade.

Logistic regression and LightGBM feed a regularized probability calibration model. The classifier omits shared market variables to reduce repeated daily effects. On the final validation window, each direction selects the first qualifying cutoff from 52%, 54%, 56%, 58%, 60%, 65% and 70%. It needs 120 aligned forecasts on 20 dates, accuracy of at least 53% and 2.5 percentage points above that direction’s base rate, plus positive signed mean return. Otherwise that side stays disabled. These are experimental heuristics. A probability of 52% is weak evidence.

Quantile regression uses feature values and disagreement between stock regressors. Pooled width calibration gives way to rolling calibration after 60 completed errors, retaining at most 250. A forecast never uses a target that has yet to mature. Frequencies can drift and the nominal 80% is not guaranteed.

## Evaluation

The panel spans 6 December 2019 to 18 December 2026. A seeded 850-symbol sample augmented with sector and audit names keeps research fits tractable. Training samples up to 100,000 qualifying stock-days per horizon. Each deployment uses up to 950 past sessions. The last 185 are split into 75 tuning, 60 calibration and 50 cutoff sessions. Probability calibration pools the first two of these windows. Horizon targets crossing a boundary are excluded. Models roll in January and July of 2025 and 2026, with an additional fit for 18 December 2026. The final fit has no subsequent outcomes in the archive.

| Horizon | Rolling observations | Up vs other accuracy | Always flat/down | Called subset accuracy | Called subset size |
|---|---:|---:|---:|---:|---:|
| 1 | 309,115 | 53.72% | 52.83% | 56.72% | 114,041 |
| 2 | 306,217 | 53.63% | 53.08% | 58.11% | 44,653 |
| 3 | 303,329 | 53.28% | 53.55% | 58.24% | 26,530 |

The broad sample contains 856–859 names per horizon. Called accuracy counts only strictly correct bullish or bearish moves. The always-flat/down benchmark applies to the full classification sample. See `walk_forward.json` for error and probability scores. Observations overlap across sessions and stocks.

On the original ten large stocks the new return MAE was slightly below v2 but slightly above zero-return MAE at all horizons. Directional accuracy was 50.08%, 49.69% and 48.43%. Range coverage reached 76.08%, 78.51% and 78.05%. The latest snapshot skews negative, with only 466, 299 and 472 positive projections among 2,185 eligible names. See `evaluation.json` for the matched comparison and snapshot counts.

Historical results informed design changes. The sample has retrospective ticker selection, changing coverage, unadjusted closes and potential survivorship effects. There is no untouched confirmation period, profitability test or guarantee of predictive advantage. Use newly saved forecasts for forward evaluation.

## Reproduction

From the project root, `python webapp/tools/evaluate_prices.py` recalculates the ten-stock comparison and current bundled snapshot. The legacy implementation under tools is for comparison only. The included panel is sufficient to train. To rebuild that panel separately, `tools/build_panel.py` requires the original full source parquet, archived daily NSE CSV directory and frozen ranker predictions parquet, in that order. The smaller project split parquets lack raw volume. The seed builder targets the original December snapshot.

# Closebook v5 forecast audit

**The largest gain came from modelling the market once per session.** The new model improved direction accuracy and mean absolute price error across the full sample at all three horizons. The absolute gains remain modest. The 95% uncertainty intervals around the direction gains still include zero.

## Which information helped?

The table shows how often the model correctly classified a higher close versus a flat or lower close. Each column uses the same forecasts. Each experiment starts from v4. The new models use market data alone, calendar data alone, or both.

| Sessions ahead | Forecasts | Always flat/down | v4 | Calendar added | Market added | Both, deployed v5 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 280,260 | 53.34% | 54.29% | 54.25% | 55.42% | 55.48% |
| 2 | 277,570 | 53.67% | 54.12% | 54.11% | 54.98% | 54.88% |
| 3 | 274,889 | 54.14% | 54.06% | 54.01% | 55.08% | 55.03% |

Adding the calendar to the market model slightly reduced two- and three-session direction accuracy. I retained the combination because it gave the lowest mean absolute error and Brier loss at every horizon. A separate stock model with overnight gaps, candle history and trailing intraday averages underperformed v4 and was excluded. No news, social posts or sentiment feeds were available with a verified history of publication times. Their contribution remains untested.

## How far off were the prices?

| Sessions | v4 MAE | v5 MAE | v5 coverage of 95% range | Average full width | 2026 coverage |
|---|---:|---:|---:|---:|---:|
| 1 | 1.7523% | 1.7447% | 95.06% | 10.38% | 93.70% |
| 2 | 2.5188% | 2.5122% | 95.08% | 14.82% | 93.75% |
| 3 | 3.1074% | 3.0978% | 95.16% | 18.22% | 94.39% |

MAE measures absolute return error as a percentage of the starting price. A one-day error of 1.7447% corresponds to about ₹17.45 per ₹1,000. The average one-day range spans roughly ₹104 per ₹1,000. Prediction ranges target each horizon separately. Overlapping forecasts on the same stock or date share risks.

## When were forecasts more reliable?

| Sessions | Estimated probability of either direction ≥60% | Share of forecasts | Direction accuracy within subset | Always flat/down on same subset |
|---|---:|---:|---:|---:|
| 1 | 55,839 | 19.92% | 62.04% | 58.67% |
| 2 | 29,700 | 10.70% | 63.37% | 60.43% |
| 3 | 22,110 | 8.04% | 63.42% | 59.93% |

Most of these forecasts were for flat or lower prices. The stronger results apply only to this subset. No forecasts have been hidden or removed from the full-sample score. The separate bullish and bearish labels also require validation and agreement with the price forecast.

**Large-company weakness remains.** On the ten-company audit basket, v5 direction accuracy was 50.41%, 50.36% and 51.37%. Always flat/down reached 51.74%, 52.55% and 52.35%. One-day MAE worsened from 1.0580% to 1.0605%. Inspect the stock-level comparison before drawing conclusions from the full sample.

## How the forecast is produced

1. The existing stock and peer ensemble produces the baseline probability and price move. The five-session ranking model and NIFTY 500 outperformance estimate retain their previous definitions.
2. For each session, the new model learns how the fraction of stocks rising over the next one, two or three closes differs from its training average. It uses 54 market inputs and eight calendar indicators. Inputs include the distribution of returns, the fraction moving over 3% in either direction, where stocks closed in the daily range, the gap between intraday and close-to-close breadth, trailing averages, weekday, month boundaries and elapsed days since the previous session.
3. One-day estimates use a small LightGBM model capped at 12 percentage points. Two- and three-day estimates use ridge regression with 80% of a capped ten-point adjustment. The app adds this adjustment to the baseline probability, then clips the result to 1–99%. The change in the price forecast is 0.65 times the probability shift times the stock’s volatility and the existing horizon-specific return slope.
4. Calibration and signal checks use a separate earlier market fit. The final 160 sessions before deployment are split into 60 for error calibration and 100 for signal thresholds. Labels crossing boundaries are excluded. The deployed market fit uses settled outcomes through the preceding close. The 80% and 95% intervals continue to incorporate up to 250 settled errors for each stock.

## Evidence and limits

The earlier archive supplies aggregate observations from 2005 to 5 December 2019. It uses rounded adjusted returns and historical EQ screens. The more recent panel starts on 6 December 2019 and uses cleaned prices. Coverage and adjustment conventions differ. Later evaluation uses January and July deployments in 2025 and 2026, ending before the 18 December 2026 deployment. The last fit has no subsequent outcomes in the archive.

This is a development replay. The same period informed the choice of model, weights and features. Circular resampling of 20-session blocks across 1,000 replicates gave approximate 95% intervals for the direction improvements of −0.13 to +2.63, −0.31 to +1.81 and −0.37 to +2.22 percentage points. These intervals do not account for model selection. Only the one-day MAE improvement excluded zero in this check. New tracked forecasts are needed to test durability.

The bundled session_accuracy.json contains the complete comparisons. To reproduce the results from the project root using the existing environment, run the following commands. The sample requires about 620 MB of temporary space.

```bash
python webapp/tools/sample.py /tmp/closebook_v5.npz
python webapp/tools/check_sessions.py /tmp/closebook_v5.npz
```

The audit refits the three variants and checks the combined forecasts against the shipped model. The earlier aggregate history is bundled for training. Runtime forecasts only use the fitted parameters and recent market panel. ACCURACY.md documents the prior version.

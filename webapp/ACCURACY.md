# Closebook v4 forecast audit

**The estimated improvement is small.** The combined forecast reduced return error and Brier loss at all three horizons on the archived sample. All six block bootstrap intervals for direction gains and MAE savings include zero. These results do not establish a durable improvement on new data. The five-session ranking model is unchanged.

## Matched historical replays

| Sessions | Stock forecasts | v3.3 direction | v4 direction | Always flat/down | v3.3 MAE | v4 MAE | Unchanged close MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 280,260 | 54.07% | 54.29% | 53.34% | 1.7531% | 1.7523% | 1.7663% |
| 2 | 277,570 | 54.09% | 54.12% | 53.67% | 2.5197% | 2.5188% | 2.5393% |
| 3 | 274,889 | 54.05% | 54.06% | 54.14% | 3.1096% | 3.1074% | 3.1305% |

Direction uses a probability above 50% for a strictly higher close. All forecasts count, including those without a label. Return MAE is the average absolute difference between predicted and realized returns, expressed as a percentage of the starting close. The website also reports rupee errors for individual stocks. The sign of the point estimate is a separate measure. Its accuracy rose from 54.26% to 54.45%, 54.48% to 54.51% and 54.45% to 54.57% respectively.

| Sessions | 95% coverage | Mean full width | 2025 coverage | 2026 coverage | Beat NIFTY 500 accuracy | Always underperform or tie |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 95.13% | 10.46% | 96.60% | 93.75% | 55.32% | 54.62% |
| 2 | 95.11% | 14.87% | 96.53% | 93.77% | 55.05% | 54.92% |
| 3 | 95.16% | 18.27% | 96.04% | 94.34% | 55.12% | 55.15% |

Widths are percentages of the initial share price. For example, the average three-session band spans about ₹183 on a ₹1,000 stock. Each horizon has a separate prediction interval. Overall coverage hides substantial variation by period and ticker. A 95% range says nothing about a 95% chance of predicting direction correctly.

**Large companies remain difficult.** On the ten-stock audit basket in engine.py, direction changed from 49.55% to 50.34%, 48.84% to 49.30% and 49.18% to 48.67%. Always flat/down beat all three. The price forecast also trailed unchanged close slightly on the one-session basket. The interface flags stocks where the model has recently trailed the direction baseline.

## What changed

These are independent adaptations of ideas discussed for the project. No proprietary weights, analyst data, transformer checkpoints or paid feeds are used.

| Inspiration | Implementation |
|---|---|
| Danelfin | Return deciles, boosted forecasts of NIFTY 500 outperformance and comparison against a naive benchmark |
| I Know First | Separate forecasts and recent settled direction hit rates for each horizon |
| Trendlyne | Compare model estimates side by side as a substitute for analyst consensus |
| Qlib | Dated model deployments and relative features calculated across stocks at the same close |
| MASTER | Interactions between stock ranks, market stress, dispersion, breadth and trend |
| Kronos | Discrete candle patterns built from normalized body, gap and closing position, plus volume buckets |
| Chronos-2 | Covariate-dependent uncertainty using the existing quantile model with updated 80% and 95% error calibration |

For each horizon, two LightGBM regressions learn binary outcomes minus their same-day training universe averages. Training prevalence is added back. One target is a rise, the other is a higher price return than the NIFTY 500. The final direction estimate is a heuristic blend of 50% prior model, 25% rise model and 25% relative model. Relative strength can diverge from absolute performance. The blended score is evaluated as a probability using Brier loss. The model contribution chart separates the effect of the blend from the original model's feature effects.

The price model mixes the earlier return estimate with a volatility-scaled move derived from this probability. A 60-session calibration period selects a 25%, 50% or 75% weight by absolute error. The next 100 sessions check both signal directions. Labels can remain unavailable. After 60 settled errors, the interval uses a finite-sample quantile of up to 250 scaled errors blended with a pooled quantile of weight 80. This shrinkage and time dependence prevent a formal coverage guarantee.

## Evaluation and reproduction

Each deployment uses up to 950 prior sessions. Peer fitting ends before the last 160 sessions. Training, calibration, gate and test labels must settle before their respective boundaries. Evaluation uses the seeded project sample, including the sector and audit names. January and July 2025 and 2026 deployments are scored through the day before the next deployment, excluding targets crossing that boundary. The 18 December 2026 models have no subsequent outcomes. Historical forecasts are reconstructed using archived inputs, with the original panel's coverage, selection and corporate action limitations.

The same historical period informed design. An initial 70% peer-rise blend reduced accuracy and was discarded. The final blend was selected after examining these results. Treat this as a development backtest. No untouched future test has been performed. To estimate uncertainty, the audit resamples 20-session circular blocks 1,000 times, keeping stocks on a given date together. This accounts for some dependence but cannot undo model selection.

From the project root, run the following with the existing environment active. The second command refreshes accuracy.json. Sample generation needs about 620 MB of temporary disk space.

```bash
python webapp/tools/sample.py /tmp/closebook_sample.npz
python webapp/tools/check_peers.py /tmp/closebook_sample.npz
```

See accuracy.json for yearly results, the basket, bootstrap intervals, mean widths, interval scores and probability errors. Older reports are retained for comparison. Use Track this forecast before the next open to measure performance prospectively.

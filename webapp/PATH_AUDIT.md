# Closebook v7 forecast path

The chart gives one price per session. A move starts at the previous plotted price. The probability in the details refers to a higher close than the original close. A path from ₹100 to ₹104 to ₹102 has an upward first arrow and a downward second arrow. Both estimates are above ₹100.

## Historical comparison

The development period was 2025. The later comparison uses 2026 forecasts with outcomes observed before the next model deployment. Earlier research on this app had already used the archive. Treat these as retrospective comparisons. The 18 December 2026 fit has no later observations in this snapshot.

| Consecutive move in 2026 | Evaluated forecasts | Previous | Path | Always flat/down | Exact previous | Exact path |
|---|---:|---:|---:|---:|---:|---:|
| Last close to day 1 | 144,367 | 54.38% | 54.50% | 53.38% | 53.56% | 53.75% |
| Day 1 to day 2 | 142,933 | 52.07% | 53.87% | 53.56% | 50.77% | 52.80% |
| Day 2 to day 3 | 141,503 | 53.52% | 53.94% | 53.55% | 51.85% | 52.75% |

Exact scoring distinguishes rises, flat prices and falls using prices rounded to paise. Other accuracy columns group flat and down. The last two steps are both predicted at the original close. No intermediate observed close is supplied to the model.

For each lead the audit resamples 4,000 sets of circular ten-date blocks, keeping stocks on the same date together and pairing both forecasts. The approximate 95% intervals for binary accuracy gain over the previous version, in percentage points, were −0.43 to +0.64, +0.03 to +3.76 and −0.82 to +1.69. All three intervals against always predicting flat/down include zero. The intervals are exploratory and do not account for model selection or multiple comparisons.

| Direction from original close in 2026 | Previous accuracy | Path accuracy | Rises caught, previous → path | Flat or lower caught, previous → path |
|---|---:|---:|---:|---:|
| 1 session | 54.72% | 54.47% | 35.26% → 38.53% | 71.72% → 68.40% |
| 2 sessions | 55.09% | 54.94% | 30.72% → 34.89% | 76.02% → 72.16% |
| 3 sessions | 56.03% | 56.00% | 33.23% → 34.99% | 75.23% → 73.70% |

The path caught more rises from the original close and missed more flat or lower closes. Its pooled accuracy on that question fell from 55.28% to 55.13%. Across 2025 and 2026 together there were 832,719 forecast and horizon pairs. The third arrow scored 53.19% against 53.46% for always flat/down. In the ten-company diagnostic basket all three arrows trailed that benchmark over the combined period. These results give limited evidence for a general improvement.

## Construction and checks

- The sample uses a fixed seed for 850 stocks plus sector and diagnostic names, with clean observed paths required. Forecast windows overlap and the same stocks recur. Each training label must finish before the deployment date. Each evaluation outcome must finish before the next deployment.
- Each lead learns the direction of its own daily move. A LightGBM model estimates the stock component relative to peers. A ridge model estimates the common market effect. The direct estimate shifts three quarters of the way from its training base rate toward a neutral prior, retaining the stock and market deviations.
- The fit combines the cumulative probability signal and price estimate with weights 0.75 and 0.25 in volatility units. Least squares balances the three daily increments against the cumulative targets, weighting those targets by the inverse of their horizon. The national event offset then uses the same conversion between probability and price. These settings are research choices. The final probability estimates need further calibration checks.
- The earlier model and path model must agree for a strong label. The earlier thresholds remain in force. Price direction and the 50% probability cutoff agreed before rounding on every evaluated path horizon. A tiny move can still display as flat.
- The five-session ranking model is unchanged. Saved forecasts preserve the original numbers.

## Reproduction

From the project root, use the research environment and the original bundled snapshot. The second command refreshes the audit JSON. The app uses the fitted weights directly.

```bash
python webapp/tools/sample.py /tmp/path_sample.npz
python webapp/tools/check_path.py /tmp/path_sample.npz
python -m unittest discover -s webapp/tests -v
```

In `path_audit.json`, `hit`, `upRecall` and `downRecall` refer to the original close. The `step` fields refer to consecutive arrows. The `exact` field counts flat separately. The `mae` field is in percentage points of return. The Brier score uses the original-close direction.

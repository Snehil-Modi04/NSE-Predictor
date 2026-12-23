# Direction and magnitude research

Run from the repository root with the app dependencies and local price archives.

```bash
python webapp/tools/direction_panel.py /tmp/direction.npz
python webapp/tools/direction_trial.py /tmp/direction.npz > /tmp/direction.json
python -m unittest discover -s webapp/tests -p test_direction_trial.py
```

The scripts only read the bundled data and model files. They leave the prospective ledger, scheduler, rankings and price forecasts untouched. Keep the row-level archive local.

## Feature audit

The existing pipeline already includes RSI, MACD, drawdowns, relative volume, sector returns and market breadth in factors.py. context_features.py supplies index, volatility, ownership and regime variables. forecast_core/experts.py already models peer relationships. Feature availability alone does not establish predictive value.

The experiment retains the served return, its probability, prior daily return, volatility and benchmark membership as a small reference model. Each comparison adds one family to that reference, then the combined model uses all 20 candidate inputs.

- Reversals combine earlier losses with slowing declines, close location, recent losing days, RSI divergence and changes in the MACD histogram.
- Momentum measures persistence, acceleration and relative strength over different windows.
- Market conditions capture breadth changes, volatility shifts, index divergence and the trend during elevated volatility.
- Sector inputs measure participation, excess return, relative performance and correlation among other members of the same group. At least three peers must have observations. Unmapped stocks retain missing values.
- Volume inputs measure fading volume after declines, close location weighted by volume, delivery changes and turnover rank shifts. These are proxies for trading pressure.

## Evaluation

The ten benchmark stocks and 200 seeded draws reproduce the earlier research universe. Membership is retrospective and may introduce selection bias. Each quarterly refit uses only origins with all three sessions elapsed before the quarter. The same settlement rule drops end-of-quarter origins from evaluation. All horizons compare the adjusted future close with the origin close in paise. The two halves of 2026 have already been examined during development. Neither is an independent final test.

Separate shallow boosted trees estimate the chance of a rise, the average scaled gain on rises and the average scaled loss on other outcomes. The price move is the probability-weighted gain less the probability-weighted loss. A rise probability above half can still produce a negative expected move. Price direction is therefore scored independently.

The report separates strictly declining closes from the combined flat and declining group. Precision measures how many predicted rises came true. Matched calls compare models at the same daily count of upward forecasts as the app. The Brier score measures probability error and MAE measures absolute return error in percentage points. Lower is better for both.

The preliminary screen requires 55% rise recall, at least the baseline recall on both declines and non-rises, and no increase in MAE. Passing this screen would still require fresh prospective testing.

## Results on the later development period

July through mid-December 2026 covered 201 stocks across 113 forecast dates. The earlier trial included three additional dates because it did not purge the September quarter boundary. Rates below are percentages. Down excludes unchanged closes.

| Sessions | Observations | Rise baseline → price | Down baseline → price | Rise at matched counts | MAE baseline → price |
|---|---:|---:|---:|---:|---:|
| 1 | 19,663 | 26.37 → 48.01 | 79.87 → 58.30 | 25.98 | 1.762 → 1.781 |
| 2 | 19,650 | 21.27 → 41.89 | 86.21 → 66.93 | 21.07 | 2.464 → 2.503 |
| 3 | 19,637 | 19.15 → 33.62 | 88.60 → 71.79 | 19.18 | 2.993 → 3.042 |

No price candidate met the screen. The one-session mean signed error improved from −0.170 to −0.006 percentage points while absolute error increased. The candidate called 44.57% of cases upward versus 23.00% for the baseline. At matched daily counts the combined classifier showed little change. Only 2,599 one-session observations had sufficient peer coverage. Improve dated sector coverage before drawing conclusions about sector effects.

One-session baseline rise recall after losses was 27.25% compared with 25.22% on other origins. This sample provides little support for treating reversals as the primary failure. During lower short-term volatility or a flat 20-session trend, baseline rise recall was 14.48%. Investigate how the existing model converts probabilities into prices across volatility conditions before adding more features. These comparisons are exploratory.

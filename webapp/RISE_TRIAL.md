# Missed rises on the serving path

No candidate met the simultaneous constraints. Keep the live forecaster unchanged.

Run from the repository root with the existing dependencies and private daily data.

```bash
python webapp/tools/rise_panel.py /tmp/rises.npz
python webapp/tools/rise_trial.py /tmp/rises.npz
python -m unittest discover -s webapp/tests -p test_rise_trial.py
```

The sample starts with the ten benchmark names plus 200 seeded draws from tickers in both archives. This retrospective universe can have selection bias. 201 had eligible forecasts in the evaluation period. Fit the classifiers on 2025, select on January to June 2026 and evaluate July 1 through December 15, 2026. Three-session settlement cutoffs keep labels inside each period. Outcomes compare each adjusted future close with the origin close at paise precision. These are cumulative directions, not consecutive steps. No overnight updates or prospective ledger observations enter this study.

| Horizon | Current rise / other recall | Validation threshold targeting 55% rise recall | Rolling threshold targeting 55% rise recall |
|---|---|---|---|
| 1 | 26.31 / 79.93 | 40.39 / 66.90 | 50.61 / 56.00 |
| 2 | 21.27 / 85.88 | 41.39 / 67.31 | 52.28 / 55.93 |
| 3 | 19.39 / 88.18 | 40.10 / 69.97 | 52.37 / 57.24 |

The constrained validation search compared the existing probabilities, class-balanced logistic regression and shallow boosted trees. It capped validation false positives at the tighter of the original count and the historical target. Existing probabilities won all three selections. The constrained cutoffs missed even more rises in the later months. Reordering the same daily number of calls and rolling thresholds were exploratory follow-ups after inspecting this period. Neither is independently validated. Reordering needs cross-sectional inference. The trial changes direction labels only, without producing revised prices.

Across 116 dates 45.28% of observed one-session outcomes rose while only 22.90% of estimates rose. During validation the corresponding figures were 46.59% and 37.20%. Of 6,733 missed rises, only 798 occurred on dates when at least 65% of the observed sample rose. Prior average stock returns were -0.109% for misses and +0.118% for correctly classified flat/down observations. These are associations. Investigate rebounds and shifts in predicted probability distributions using a fresh period before changing live inference.

The JSON reports percentages for metrics, percentage points for signed error and paired 95% gain intervals (rise then other, 10-session blocks). Feature means use raw units. Thresholds and scores are fractions. Do not tune on the prospective ledger.

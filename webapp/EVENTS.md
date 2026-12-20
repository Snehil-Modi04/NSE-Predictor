# Closebook v6 • Indian market events

The calendar adds two market-wide effects. There are no party, candidate, industry or stock coefficients. The five-session ranker remains unchanged.

## Reading the forecast

- **Diwali.** During the five calendar days preceding the festival, the fitted adjustment adds two percentage points to the estimated probability of a higher close, subject to the existing 1–99% limits. A 48% forecast becomes 50%. The market component of the price changes using the existing volatility and horizon slope. This is not a predicted 2% price rise. The adjustment ends on the festival date.
- **Policy.** The Union Budget, Lok Sabha counting, RBI monetary policy meetings and selected national decisions share one uncertainty estimate. The optional stress range is about 2.8% wider than the main range. The point forecast, direction and primary 95% range keep their original values for these events. The stress range has no guaranteed coverage.
- **Timing.** Scheduled events become active up to five calendar days before the listed date. Event context remains visible through three days afterwards. Unexpected policy changes become visible no earlier than the calendar day after publication. The next known date may be displayed in advance without affecting the model. Overlapping policy events count once.
- **Examples.** In Historical replay, open RELIANCE on 5 November 2026 or 3 December 2026. The first shows a festival adjustment. The second shows the RBI scenario. On 18 December the next listed meeting ends on 5 February 2027.

## How much did this change?

The historical test uses the same 832,719 forecast outcomes as v5. Each horizon counts the classification of a higher close versus flat or lower, including unlabelled forecasts.

| Sessions | All dates v5 | All dates v6 | Pre-Diwali v5 | Pre-Diwali v6 | Pre-Diwali forecasts |
|---|---:|---:|---:|---:|---:|
| 1 | 55.48% | 55.52% | 50.86% | 53.96% | 4,314 |
| 2 | 54.88% | 54.96% | 49.30% | 54.13% | 4,306 |
| 3 | 55.03% | 55.11% | 50.33% | 55.28% | 4,298 |

**Only seven distinct forecast dates across two Diwalis** contribute to the festival comparison. Stocks on the same day share the market shock. Thousands of stock forecasts do not provide thousands of independent festival observations. These are development results. A repeatable gain remains unproven.

On the 80 policy-window dates, the wider scenario increased one-session historical coverage from 94.40% to 94.79%. The 95% interval score, which penalises both width and misses, worsened from 15.21 to 15.23. It also worsened slightly at two and three sessions. This is why the scenario appears separately. The policy section of event_audit.json compares that scenario against the primary band.

## Guardrails

The event fit uses the daily archive before 2025, with 19 Diwalis and 22 scheduled policy events that have observations in their windows. The estimated festival shift compares market breadth with its trailing 60-session baseline across three horizons. The policy estimate compares the next session’s root mean squared stock return with the recent baseline on a logarithmic scale. Hand-selected surprise announcements are excluded from fitting.

Each event contributes one observation. The fit requires at least 12 events, uses a median and shrinks it toward zero with 60 zero-effect observations in the weighting formula. The hard caps are two percentage points for the festival adjustment and 8% relative widening for the stress scenario. These are design choices. The fitted effects are frozen. A new entry cannot retrain them. Both are applied outside the existing v5 models. Range calibration continues using v5 residuals.

## Calendar maintenance

The bundled events.csv contains source links and conservative availability dates. The file covers Diwali from 2006, elections from 2009, budgets from 2014 and scheduled RBI meetings from April 2024 through February 2027. The 2027 festival date is provisional and does not establish an exchange session. Older budget dates without an advance source start on presentation day. Historical availability dates are reconstructed assumptions. Political coverage is selective, with examples including demonetisation, GST, corporate tax reform and the national lockdown. No live news monitoring or sentiment analysis runs.

For additional dates, stop the server and create or extend `webapp/local/events.csv` with this header.

```csv
date,type,label,known_from,source
```

Use ISO dates, a short neutral label and a public HTTPS source. Allowed types are diwali, budget, election, mpc and policy. Reserve diwali for that festival. Use policy for unexpected national decisions. Set known_from to the first date the information was available by the close. For policy it must be later than the announcement date. Do not backdate news. For a rescheduled event, review the historical schedule before editing the source calendar. The app rejects conflicting dates for the same type. Restart to load changes. Replays can change with edits, while tracked forecasts remain saved.

The historical audit ignores local additions. To reproduce it from the project root using the existing Python environment, run the following commands.

```bash
python webapp/tools/sample.py /tmp/events_sample.npz
python webapp/tools/check_events.py /tmp/events_sample.npz
```

The optional tools/fit_events.py script rebuilds the two coefficients from the bundled historical archive. FORECAST_AUDIT.md describes the underlying v5 model.

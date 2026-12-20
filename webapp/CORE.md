# Serving policy and forward evaluation

The deployed pipeline lives in `webapp/forecast_core`. The root research package remains independent. The diagnostics below distinguish the shared stack from the final routing policy. Reproduce the development comparison from the project root with `python webapp/tools/benchmark_direction.py`.

| 2026 sample | Eligible three-step paths | Earlier consecutive direction | Served consecutive direction | Earlier direction vs origin | Served direction vs origin |
|---|---:|---:|---:|---:|---:|
| Ten benchmark stocks | 2,357 | 51.63% | 51.85% | 53.87% | 54.04% |
| Ten other stocks | 2,360 | 51.67% | 52.12% | 52.94% | 53.15% |

Metrics compare unrounded changes on complete paths, counting up versus flat or lower. Mean absolute return error went from 1.6982% to 1.6979% on the benchmark and from 2.0421% to 2.0394% elsewhere in this sample. These are development comparisons. We inspected results to choose the policy. Overlapping outcomes and common market moves reduce the effective sample size. The results cannot establish a gain on unseen data.

The benchmark comprises RELIANCE, TCS, INFY, HDFCBANK, SBIN, ITC, MARUTI, HINDUNILVR, AXISBANK and BHARTIARTL. It is a fixed list with no automatic market-cap classification. The shared stack alone reached 50.49% on benchmark arrows, so these names start from the earlier price path. Elsewhere the deployed model uses the shared stack. Its 52.12% on the second sample exceeded the additional correction's 52.06%.

Every 21 eligible observations the correction fits three daily direction targets per stock using up to 315 settled paths. The shared ridge model blends equally with a regime model after 35 matching observations. High volatility takes precedence when five-day volatility exceeds 1.4 times sixty-day volatility. A twenty-day market move within 1.5% is sideways. Other moves determine bull or bear. The benchmark candidate shrinks later changes toward the first estimated level. A separate 63-row validation block selects weight 0, 10, 20 or 30 percent, using a 42-observation half-life and three-row embargoes. Consecutive direction must improve with no increase in origin-direction loss or return MAE.

The correction can use dated operating returns on capital, free cash flow, leverage and cash conversion. The data covers just three issuers. Missing reports have an explicit availability flag. Simple headline rules assign positive, negative or unclear wording to NSE notices. Up to seven days of decayed wording scores enter the candidate. A tag alone cannot trigger a fixed price change. The short news history gives no basis to claim predictive value. The reference valuation scenario remains separate.

## Forward protocol

Reserve the first 63 NSE forecast dates from 21 December 2026 and three further settlement sessions. The online worker stores same-day closing projections for the fixed benchmark in SQLite. It records the baseline simultaneously, rejects revisions and checks a code and model fingerprint. Missing dates cannot be reconstructed. The primary metric is consecutive direction. The report includes absolute return error, the unchanged-price baseline and coverage counts. A partial report cannot certify a complete run.

This evaluates a fixed online policy. Previous settled observations may update rolling estimators as in live use. No future label enters an earlier prediction. The report withholds aggregate scores until settlement. Keep this checkout, external input conventions and database unchanged. Live users can still see individual outcomes, so avoid tuning on them. The earlier historical tables below evaluate the intermediate stack before the benchmark override.

# Closebook forecast architecture

## What changed

The three-session path remains the reference for the new forecast. Specialist models can revise it after a separate test in each turnover group. This is a prediction application. The five-session relative ranking still uses its original weights and eligibility rules. The long-term valuation calculation has no vote on the next three closes.

1. Compute the original path and dated market, sector, stock, peer and national-event components.
2. Average turnover percentiles over the last 20 sessions. Use the bottom 30%, middle 40% or top 30% band to select a specialist. This is a turnover proxy. It does not measure the bid–ask spread. Missing turnover keeps the reference forecast.
3. Fit separate regularised models for 19 mapped sector groups and three turnover bands. Omit the sector model for unmapped symbols. Build links to up to five other stocks among the mapped names, using the previous 120 sessions of market-relative returns. Require 90 valid observations per name, remove self links, require correlation above 0.15 and rebuild every 21 sessions. The peer model sees the current and five-session moves of linked stocks.
4. Feed six trailing windows spanning 60 sessions into a shared 20-unit neural network. Its inputs include returns, relative performance, turnover, delivery, linked stocks and market conditions. It learns all three horizons together. This is a pooled temporal network trained in NumPy.
5. Reserve 125 sessions for probability calibration, with three-session label cutoffs. Compute a rolling blend from each stock’s previously settled squared probability errors over 126 sessions. Require 45 observations per challenger. Cap individual contributions at 20% and joint contributions at 40%.
6. Train a separate correction for each turnover band on earlier out-of-sample predictions. It uses specialist disagreements, the rolling blend, global conditions, price ranks, ownership and valuation context. Reserve the last 85 sessions for a further decision. Require a lower Brier score, no deterioration in both direction measures and at most 0.002 percentage points of extra mean absolute return error. The maximum correction is 4.5 probability points. A failed test keeps the reference path. Price changes and probabilities share the same volatility conversion. The weights shown under Reliability explain the intermediate blend.
7. Fit three market models on daily observations. Compare domestic inputs, domestic plus international inputs and those inputs plus overnight changes. The additional information must lower validation mean squared error for the relevant outcome. Pre-open uses a maximum eight-point revision and estimates a market-wide opening gap separately. The gap is the mean of available stock gaps. It is not a NIFTY opening forecast.
8. Track the Brier score, six-bin absolute calibration gap, directional benchmark and recent drift over up to 180 settled forecasts per horizon. A watch appears when the latest 40 outcomes raise mean Brier loss by more than 0.025 against the earlier period, with at least 120 outcomes. This is a monitoring threshold. The internal rolling residual quantiles remain available for calibration checks. There is no guarantee of 95% coverage.

## Historical comparison

Matched rows use the same forecast date, stock and horizon, and exclude outcomes crossing the next deployment. A stock can appear repeatedly. The historical comparison uses the existing fixed-seed sample of 850 stocks plus mapped companies and the diagnostic basket.

| 2026 metric | Original path | Combined |
|---|---:|---:|
| Direction relative to the original close | 55.13% | 55.48% |
| Consecutive arrows, up versus flat/down | 54.10% | 54.25% |
| Consecutive arrows, flat scored separately | 53.10% | 53.26% |
| Mean Brier loss | 0.24574 | 0.24553 |
| Day one rises caught | 38.53% | 36.88% |
| Day one flat or lower closes caught | 68.40% | 70.31% |

There were 428,803 stock, date and horizon combinations in 2026. Always predicting flat/down scored 53.49% on the binary arrows. The newer correction applied to roughly 22% of day-one rows. For 215,150 qualifying overnight outcomes the combined closing forecast scored 56.64% on original-close direction and the overnight update scored 56.80%. The overnight subset is different from the whole set. In this subset the first binary arrow improved from 55.49% to 56.48%. The second declined from 54.93% to 54.49%. The third changed from 55.07% to 55.18%. The ten-stock diagnostic basket across both years lost accuracy on consecutive moves, from 50.50% to 50.12%. This remains below the 51.83% benchmark for that basket.

2025 provided early predictions for fitting the correction. It had no deployments with an active correction. This is retrospective research. The model design evolved after inspecting the archive, including 2026. Observations within and across dates are dependent. The audit uses 4,000 paired draws of ten-date blocks to express uncertainty. The original-close direction gains for the three horizons have approximate 95% intervals of 0.05 to 0.51, 0.07 to 0.79 and 0.02 to 0.82 percentage points. These intervals ignore model selection and multiple comparisons. The second and third arrow intervals for the close model both include zero. The 18 December deployment has no subsequent observations in the bundled panel. A prospective run with frozen inputs and saved forecasts is required for an independent test.

## Global observations

Historical changes were calculated from FRED series [S&P 500](https://fred.stlouisfed.org/data/SP500), [Nasdaq Composite](https://fred.stlouisfed.org/data/NASDAQCOM), [Nikkei 225](https://fred.stlouisfed.org/data/NIKKEI225), [US ten-year yield](https://fred.stlouisfed.org/data/DGS10), [Brent](https://fred.stlouisfed.org/data/DCOILBRENTEU), [broad dollar index](https://fred.stlouisfed.org/data/DTWEXBGS) and [USD/INR](https://fred.stlouisfed.org/data/DEXINUS). Only derived changes are in the snapshot. Historical releases are reconstructed using the following India-time availability assumptions. They cannot account for source revisions.

| Observation | First model use |
|---|---|
| US equity indices | 05:00 on the next calendar day |
| Nikkei close | 14:00 on the same date |
| US Treasury yield | 08:00 after two calendar days |
| Brent spot, broad dollar, USD/INR | 08:00 after ten calendar days |

The app uses 15:30 IST at the completed close and up to 09:00 IST on the next session for overnight data. Historical clocks assume standard sessions. The latest observation of each series is used, with a 96-hour expiry from modeled availability. Overnight inputs must arrive after the previous close. Live downloads use first receipt time. A feed outage can leave the pre-open update unavailable. The [17 December bond report](https://www.informistmedia.com/MoneyWire/66996/India-Gilts-Review-Sharply-down-as-oil-above-85-bbl-dampens-market-sentiment) and [SBI Securities market mirror](https://www.sbisecurities.in/fileserver/research/reports/Daily%20Market%20Mirror%20%2017-12-2026.pdf) supply individual observations of the India ten-year yield and 16 December cash flows. These sparse observations are context only.

## Business and announcements

Company URLs and timestamps are stored with each input. The bundled historical statements span FY2022 through FY2026 for Reliance Industries, Infosys and TCS. Older observations support trend calculations. FY2025 comparison values become eligible with the FY2026 disclosures. Earlier timestamps for the first release have not been assumed. The history uses consolidated INR crore and share counts in crore. For Reliance the share count is approximated from paid-in capital and face value. Debt includes borrowings and lease liabilities and excludes deferred supplier and spectrum obligations. Cash excludes investments. FCF uses operating cash less capital spending, including intangible investment. Infosys reports this expenditure net of sale proceeds. Comparisons can be affected by acquisitions, share changes and exceptional items.

ROIC uses operating earnings after effective tax over period-end equity plus debt less cash. Incremental ROIC requires an increase in that capital. ROCE uses operating earnings over debt plus equity. The persistence count measures years with ROIC of at least 12% over five consecutive statements. It is a descriptive threshold. Customer concentration, market share, price growth, contingent liabilities and maintenance spending require separate evidence. Missing inputs remain missing.

The illustrative DCF uses the mean of up to three consecutive FCF observations with two positive recent years. It projects five years at 6%, discounts at 11.5%, assumes 4% terminal growth and deducts net debt and minority interest. Reverse DCF solves for the five-year growth rate at the current price. Margin of safety is one minus price divided by the scenario value. Assumptions are fixed research examples. This simplified calculation is sensitive to reinvestment, interest classification and business mix. It is disabled for mapped financial firms. Owner earnings use operating cash less reported maintenance spending or a clearly identified FCF proxy.

The disclosure reader processes the [NSE announcement feed](https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml). The initial sample includes 25 matched notices across 17 names, plus three issuer releases. Text processing uses phrase rules and local negation checks. It does not analyse full attachments. A surprise requires a nonzero estimate recorded before release in the same units. The included Infosys estimate uses the [seven-brokerage preview](https://economictimes.indiatimes.com/markets/stocks/earnings/infosys-q2-results-preview-will-the-results-provide-oomph-to-surging-it-stocks/articleshow/135107078.cms). Company statements and news tags are separate research context. The sample cannot support training a reliable return forecast from these events.

## Add dated data

Stop the server, add files in the local folder, then restart. No local input is required to use the snapshot. Use ISO timestamps with explicit timezone offsets. A historical availability timestamp must describe when the observation was known to the forecaster.

- `local/annual.csv` follows the bundled header. Use positive expense magnitudes, effective tax as a fraction and a source URL. Optional additional columns are `maintenance,contingent,concentration,market_share,price_growth`. The last three use percentage units. A revised period needs its own timestamp. Use `local/earnings_history.csv` for older abbreviated historical rows.
- `local/releases.csv` follows the bundled header. The optional estimate, timestamp and source must relate to the exact reported metric. Empty cells suppress the surprise. Live RSS records go to `local/announcements.csv`.
- `local/world.csv` takes `available,field,value`. GIFT, USDINR, DXY and FUTURES_OI are percentage changes. OPTIONS_IV and INDIA10Y are percentage levels. FII and DII are net cash flows in ₹ crore. DGS10 is a change in basis points. Other fields in the bundled file use percentage changes. The broad dollar index and DXY are distinct series. No GIFT Nifty or derivatives archive is supplied. Inputs with fewer than 100 observed training rows are omitted by the market fit. Live international observations go to `local/international.csv`.
- After updates, a new fit is needed before eligible additional input columns can receive model coefficients. Historical reports reflect the bundled archive. During verification, the live NSE RSS feed returned announcements and the FRED CSV endpoint returned HTTP 503. The FRED download logic was also tested with sample responses and simulated outages. Preserve prior inputs when reproducing an earlier experiment.

## Verification

Run from the project root in the existing environment.

```bash
python audit_forecasts.py
python -m unittest discover -s webapp/tests -v
python -m unittest discover -s tests -v
```

To recompute the audit from the bundled panel and fitted models, use `python audit_forecasts.py --replay`. This replaces the audit JSON. Run on a copy without private observation overrides. The training entry point also fits the specialists, international models and correction after the path models. The ranker source and original frozen experiment remain independent.

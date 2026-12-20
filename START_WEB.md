# NSE_Ranker • Closebook v6

## Update the existing project on macOS

1. Stop the server with **Ctrl+C**. Make a copy of your current `webapp/` folder, particularly `webapp/local/` and any calendar edits.
2. Extract `NSE_Ranker_Forecast_v6.zip` outside your project. Move the new `webapp/` and this guide into the project root beside `requirements.txt`. If you moved the old folder out first, copy its `local/` folder back. The ZIP contains no personal tracking database. Merge any custom holiday entries.
3. Check that `webapp/app.py`, `webapp/daily.zip`, `webapp/market_panel.npz`, `webapp/rank_seed.npz`, `webapp/quality.npz`, `webapp/peers/`, `webapp/session_models.json` and `webapp/folds/` are together. Keep the bundled data files compressed. Keep your original five-session ranker, datasets, results and virtual environment.

Run in the VS Code terminal from `NSE_Ranker/`.

```bash
source .venv/bin/activate
python webapp/app.py
```

Open [Closebook](http://127.0.0.1:8765/). The first forecast loads the market panel and may take several seconds. Stop with **Ctrl+C**.

- If a dependency is missing, use the existing Python 3.12 environment and run `python -m pip install -r requirements.txt`. If LightGBM reports a missing libomp on macOS, run `brew install libomp`.
- Use `python webapp/app.py --offline` to skip network checks or `python webapp/app.py --port 8888` for [another port](http://127.0.0.1:8888/).
- Run `python -m unittest discover -s webapp/tests -v` for local checks. Tests use temporary databases.

## National events in v6

Keep `events.csv`, `events.py` and `event_parameters.json` inside the supplied webapp. No new dependency or API key is needed. Under **Historical replay** select RELIANCE on 5 November 2026 to see the Diwali adjustment or 3 December 2026 to see the policy stress scenario. Historical replays use the event information available at the selected close. Old tracked records preserve the numbers originally saved.

Read `webapp/EVENTS.md` for the latest comparison, limitations and optional calendar updates. The calendar is curated. The Refresh button updates market data only. An exchange holiday or special session must still be entered separately in calendar.json.

## Forecast details

Open **Model accuracy → Did the market adjustment help?** to compare the new model against the prior version on up to 60 settled forecasts for the selected stock. The last two columns show how often the model assigned at least 60% probability to either direction and how often that subset was correct.

**What drives these forecasts?** now shows a market adjustment in percentage points. A model trained on daily NSE data from 2005 onward estimates whether a larger or smaller share of stocks will rise than usual. The price effect is included under Market. No new packages or API keys are required.

The main chart shows a 95% prediction range at each horizon. Open **What drives these forecasts?** for the narrower 80% range, the probability of beating the NIFTY 500 and the model comparison. Forecasts already tracked retain their original ranges. The chart also reports observed NIFTY 50 changes over one and five sessions when available.

**Below recent baseline** means this stock’s up versus flat/down accuracy fell below always predicting flat/down over up to 250 completed forecasts at that horizon. This check requires 30 outcomes. It is separate from the pooled signal thresholds. The **Model accuracy** tab focuses on a shorter window of 60 completed forecasts.

See `webapp/FORECAST_AUDIT.md` for the comparison with v4. Historical coverage and direction accuracy measure different things. The latest fit deployed on 18 December has no subsequent closes in this archive.

## Model inputs and explanations

Keep the entire bundled `webapp/` together, including its new CSV and Parquet files. The normal app uses the existing project dependencies. Optuna is only needed to train models.

- On **Forecast**, expand **What drives these forecasts?**. The contribution table separates the baseline price model, historical skew and probability effect. Small differences reflect rounding.
- **Market and company data** shows P/E, ownership, quarterly changes, available macro values, the sector return and five-session rank percentile. Higher percentiles indicate stronger relative rank. The volatility percentile compares recent market volatility with its own history.
- **What affects the up probability?** switches between 1D, 2D and 3D. Each bar shows the direction and size of an effect in log-odds units. The probability shown is for a strictly higher closing price.
- In **Rankings → Daily NSE rankings**, select **At this close** to inspect the selected date’s reconstructed short-horizon estimates. **Forecast →** always opens the latest forecast. Existing saved rankings and tracked forecasts remain intact.
- Read `webapp/FORECAST_AUDIT.md` for measured performance and limitations. Historical replays use the new model suite. Some horizons retain an earlier probability model when it passed the paired checks with lower validation error.

### Updating external data

Online updates also attempt to fetch NSE daily index and company P/E reports. These are optional. Missing index returns can fall back to NIFTYBEES. A missing valuation expires after 45 calendar days. The app stores new reports under `webapp/local/context/`. For an offline update, add the original NSE index and P/E reports as `indices-YYYY-MM-DD.csv` and `pe-YYYY-MM-DD.csv` in that folder for a newly imported trading date and restart.

The bundled repo, INR per USD and shareholding history ends on 26 October 2026. These three feeds need dated local updates. Missing repo and currency observations remain blank. Ownership expires 155 days after quarter-end. To extend them, stop the server and put the following optional files under `webapp/local/`. Use ISO dates and only values available at the close of the indicated session.

- `macro.csv` uses the header `date,repo_pct,repo_obs,inr_per_usd,fx_obs`. Use percentages for repo and rupees per USD. The observation dates must predate the session date. Supply a row for each session with a known value.
- `ownership.csv` uses `date,symbol,asset,quarter_end,filing_day,promoter_bp,fii_bp,dii_bp`. Use the first session after filing when the information was available. Enter ownership in basis points. Match the asset identifier from the earlier record for sequential changes. Keep one row per symbol and availability date.

Restart to load the files. Back up local records first. Revised inputs can change replayed forecasts. Saved forecasts remain fixed.

## Phase 2 • Cleaner prices and signal checks

Go to **Forecast → Model accuracy → Direction and signal balance**. Each horizon uses up to 60 completed historical forecasts for the selected stock. Compare positive price projections and mean up probability with actual rises. The last columns show the bullish, bearish and undecided counts and the hit rate on calls. A dash indicates no calls. Expand **What drives these forecasts?** to see each reason and the probability cutoffs. The report in `webapp/PHASE2.md` compares both versions.

The displayed latest price is the exchange close. The chart converts older prices to current share units using known adjustments. Forecast errors and realised moves use the share units on the forecast date. When they differ, the comparison shows the raw close as well. An excluded observation contributes no error. Missing data or flagged jumps can temporarily prevent forecasts. Funds are excluded from company forecasts.

### Optional verified share changes

The historical adjustment archive ends on 26 October 2026. The app flags post-archive jumps of at least 25% and checks supplied previous closes. It cannot identify every action. See `webapp/quality.json` for unresolved jumps in the bundle. Do not infer a split from a price drop.

If you have verified an NSE split or bonus after that date, stop the server and create or extend `webapp/local/actions.csv` with the following header. The second line is a fictional two-for-one example. Replace it with real data or leave the file absent.

```csv
date,symbol,shares_after,shares_before
2026-12-21,EXAMPLE,2,1
```

Use the first trading day in the new share units. Enter the total number of shares after and before the event. Use one row per symbol and date. Restart the app. For ranking history, enter verified changes before the affected update runs. The app preserves saved forecasts, rankings and settled ranking results. It can recompute historical forecast comparisons using newly verified data. The file does not handle dividends, mergers or ticker changes. Smaller discontinuities may go undetected.

## Phase 1 • Dynamic rankings

Choose **Rankings → Daily NSE rankings**. The first launch reconstructs 38 archived rankings through 18 December 2026. The model stays frozen. The app uses your existing project files and verified weights from `results/` when present, otherwise `reference/`. Keep the original Python modules, frozen manifest and model directory in place. No new training, manual feature file or replacement virtual environment is needed.

- **While open** the server checks completed NSE files at launch, every 30 minutes and on Refresh. The current session becomes eligible after 15:45 IST. Updates depend on NSE publishing the full file. Closebook downloads missing sessions in order, recomputes daily indicators, scores eligible stocks and saves dated snapshots. The Rankings page checks for changes every 30 seconds.
- **While closed** you can enable the optional per-user macOS LaunchAgent below. It runs once on load and every 30 minutes while the Mac is awake and you are logged in. Missed dates are processed on the next successful run. This is local scheduling, with no cloud service. If macOS blocks access, keep the project in a readable development folder and check the log at `~/Library/Logs/Closebook.log`.
- **Offline** use `python webapp/app.py --offline`. Import the official full NSE security CSV in date order using the footer button. The file needs EQ prices, volume and turnover. Full CSV means the archive named `sec_bhavdata_full_DDMMYYYY.csv`. A partial file or a missing date stops automatic ingestion. Check the exchange holiday schedule before editing `webapp/calendar.json`. Dates use YYYY-MM-DD under `closed` or `extra`.
- **History** shows rank change from the preceding saved board. Positive means the stock moved up. Replay denotes a reconstructed or late board. Pre-open means the ranking was saved before the next scheduled open. Old rankings and personal forecast snapshots stay in the existing tracking database.
- **Results** become available after importing the sixth session following the signal. The ranker assumes entry at the next open and exit at the sixth open, five trading intervals apart. Use **Latest completed result** for the top 20 average, eligible universe average, Rank IC and number of observed outcomes. Results are gross of trading costs. Forecast buttons always use the most recent close.

### Optional Mac scheduling

From the project root with your virtual environment active, run the following command once to enable checks when the website is closed.

```bash
python webapp/tools/mac_schedule.py install
```

Use `python webapp/tools/mac_schedule.py status` to inspect the job or `python webapp/tools/mac_schedule.py remove` to stop it. Reinstall after moving the project. The job writes only local application data and logs. For a single update without starting the website, run `python webapp/app.py --update-only`.

### Data limits

The five-session ranker retains its original historical data and weights. For later sessions the app checks gaps and previous closes, skips unresolved jumps and adjusts open-to-open returns when verified share changes are available. Its price returns exclude cash dividends and trading costs. The reference-day check only verifies that reconstruction.

## Read a forecast

Each projected change starts at the last close. A green or red point shows its sign. The band targets 95% coverage per horizon. Known share adjustments are included when scoring forecasts. The up probability measures a strictly higher close. Its complement includes flat closes.

Expand **What drives these forecasts?** for the market, sector and stock contributions, input availability and signal checks. A label requires agreement between the projected price move and the probability cutoff. Both directions must qualify on earlier sessions before the model enables either label. No clear signal can mean disagreement, insufficient probability or no qualifying cutoff. The model does not force a fixed number of bullish or bearish stocks.

**Tracked** preserves the original forecasts in SQLite. The same ticker and date can only be saved once, so an existing v2 record will retain the old estimate. **Historical replay** reconstructs v6 estimates from 2025 onward. **Rankings** continues to use the existing five-session model and its own dated inputs.

## Data and maintenance

The data snapshot ends on 18 December 2026. Refresh checks completed NSE daily files. For gaps, use **Import NSE CSV** in chronological order. Extend `webapp/calendar.json` for later exchange holidays and special sessions. Older daily imports without turnover are rechecked against the full file before ranking. Chart history and local records persist across restarts.

The original v3 forecast panel includes exact NIFTY returns and ranking scores through 26 October 2026. The current forecast panel adds the next 38 reference rankings and index reports through 18 December 2026. Subsequent new sessions can use the day’s saved board when its model fingerprint matches the reference. The app uses NIFTYBEES as a labelled proxy when available. It uses no stale five-day scores. A complete matching latest-date `data/live.parquet` can supply fresh scores through the bundled reference ranker. Restart after replacing this file. Sector baskets cover 182 of the 2,438 searchable symbols. Unmapped stocks use market and stock components only.

The ZIP already contains fitted models. Refresh updates inputs. To refit after accumulating new closes, stop the server, run `python -m pip install -r webapp/requirements-research.txt` once and then `python webapp/tools/fit.py --latest` in the full project environment. This offline operation adds a dated fold, leaves saved forecasts intact and uses the latest imported session as the deployment date. Back up model files before research runs. Running without the flag rebuilds the original research folds and evaluation from the panel. It resets the active manifest. See `webapp/FORECAST_AUDIT.md` for the underlying v5 results and `webapp/RESEARCH.md` for the earlier research notes.

Keep the market archives and private tracking database out of public commits. Review data-provider redistribution terms before publishing.

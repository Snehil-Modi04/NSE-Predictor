# NSE_Ranker • Closebook v3

## Update the existing project on macOS

1. Stop the server with **Ctrl+C**. Make a copy of your current `webapp/` folder, particularly `webapp/local/` and any calendar edits.
2. Extract `NSE_Ranker_Webapp_v3.zip` outside your project. Move the new `webapp/` and this guide into the project root beside `requirements.txt`. If you moved the old folder out first, copy its `local/` folder back. The ZIP contains no personal tracking database. Merge any custom holiday entries.
3. Check that `webapp/app.py`, `webapp/daily.zip`, `webapp/market_panel.npz` and `webapp/folds/` are together. Leave both data archives compressed. Keep your original five-session ranker, datasets, results and virtual environment.

Run in the VS Code terminal from `NSE_Ranker/`.

```bash
source .venv/bin/activate
python webapp/app.py
```

Open [Closebook](http://127.0.0.1:8765/). The first forecast loads the market panel and may take several seconds. Stop with **Ctrl+C**.

- If a dependency is missing, use the existing Python 3.12 environment and run `python -m pip install -r requirements.txt`. If LightGBM reports a missing libomp on macOS, run `brew install libomp`.
- Use `python webapp/app.py --offline` to skip network checks or `python webapp/app.py --port 8888` for [another port](http://127.0.0.1:8888/).
- Run `python -m unittest discover -s webapp/tests -v` for local checks. Tests use temporary databases.

## Read a forecast

Each projected change starts at the last close. A green or red point shows its sign. The band targets 80% coverage per horizon. Price jumps from corporate actions can affect raw returns. The up probability measures a strictly higher close. Its complement includes flat closes.

Expand **What drives these forecasts?** for the market, sector and stock contributions, input availability and signal checks. A label requires an aligned price change and probability cutoff learned from previous sessions. No clear signal can mean disagreement, insufficient probability or no qualifying cutoff. The model does not force a fixed number of bullish or bearish stocks.

**Tracked** preserves the original forecasts in SQLite. The same ticker and date can only be saved once, so an existing v2 record will retain the old estimate. **Historical replay** reconstructs v3 estimates from 2025 onward. **Rankings** continues to use the existing five-session model and its own dated inputs.

## Data and maintenance

The data snapshot ends on 18 December 2026. Refresh checks completed NSE daily files. For gaps, use **Import NSE CSV** in chronological order. Extend `webapp/calendar.json` for later exchange holidays and special sessions. Missing flow data from older local imports stays missing. Chart history and local records persist across restarts.

Exact NIFTY returns and frozen historical ranker scores end on 26 October 2026. The app uses NIFTYBEES as a labelled proxy when available. It uses no stale five-day scores. A complete matching latest-date `data/live.parquet` can supply fresh scores through the bundled reference ranker. Restart after replacing this file. Sector baskets cover 182 of the 2,438 searchable symbols. Unmapped stocks use market and stock components only.

The ZIP already contains fitted models. Refresh updates inputs. To refit after accumulating new closes, stop the server and run `python webapp/tools/fit.py --latest` in the full project environment. This offline operation adds a dated fold, leaves saved forecasts intact and uses the latest imported session as the deployment date. Back up model files before research runs. Running without the flag rebuilds the original research folds and evaluation from the panel. It resets the active manifest. See `webapp/RESEARCH.md`.

Keep the two market archives and private tracking database out of public commits. Review data-provider redistribution terms before publishing.

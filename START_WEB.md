# NSE_Ranker web app

Save this guide in the project root, beside `requirements.txt`. If you already merged the full update, skip to **Start the app**.

## Install the full update on macOS

1. Stop the server with **Ctrl+C**. Back up `webapp/local/` if you have saved forecasts or imported prices.
2. Extract `NSE_Ranker_webapp.zip` outside the project. Open the extracted folder and locate the `webapp` directory containing `app.py`.
3. Copy its contents into the existing `NSE_Ranker/webapp/`. Merge subfolders and replace matching files. Keep your existing `local/` directory and any custom calendar entries. Leave `daily.zip` compressed.
4. Check that the path is `NSE_Ranker/webapp/app.py`. Keep your existing virtual environment, datasets and ranking models. The forecast model is already trained.

## Start the app

Open the VS Code terminal in `NSE_Ranker/` and run

```bash
source .venv/bin/activate
python webapp/app.py
```

Open [Closebook](http://127.0.0.1:8765/) and keep the terminal running. Press **Ctrl+C** to stop.

- If Python reports a missing dependency, run `python -m pip install -r requirements.txt` in the activated environment and start the app again.
- If LightGBM reports a missing `libomp.dylib` on macOS, run `brew install libomp`.
- For offline use, run `python webapp/app.py --offline`.
- If port 8765 is busy, run `python webapp/app.py --port 8888` and open [port 8888](http://127.0.0.1:8888/).
- To check the installation, run `python -m unittest discover -s webapp/tests -v`.

## Data flow

- **Forecast** searches 2,438 symbols in the included price snapshot. Each horizon has a Ridge and LightGBM return ensemble, a calibrated up classifier and an 80th-percentile absolute error model with rolling conformal scaling. The ten-stock basket is a volatility proxy. Moves use the same last close. Up means strictly above that close. These point estimates were slightly less accurate on the ten-stock historical sample than an unchanged-close baseline. See the Method dialog and evaluation.json. Limited history, low prices, jumps and one-price bars may prevent a forecast.
- **Rankings** shows the five-session cross-sectional ranking. It prefers an optional prepared data/live.parquet snapshot, then your existing results/predictions.parquet, then historical validation replay. Saved scores are read directly. For on-demand scoring the app imports the existing predict_day.py, checks the frozen model hashes and uses results/frozen.json if present, otherwise reference/frozen.json. A prepared snapshot needs the same date, symbol, asset, eligible and feature fields as predict_day.py. The app does not read data/test.parquet or run any training or evaluation command. Dates in the rankings are historical unless you provide fresh ranker inputs. A forecast button opens the corresponding symbol using the latest available price snapshot. Symbols may change over time.
- **Tracked** stores immutable forecast snapshots and compares each one to the actual closing prices as they arrive. If you already tracked stocks in standalone Closebook, stop both servers and copy its local/tracker.sqlite3 into webapp/local/ before first launch. Never overwrite an existing log. Alternatively set the CLOSEBOOK_DB environment variable to the absolute path of your existing log and use only one server at a time.
- **Refresh** checks the official full NSE price file on launch, every 30 minutes while running, and on demand. It updates the price tracker only. It cannot derive the full cross-sectional ranker features from one daily file. For unavailable files use Import NSE CSV in date order. Extend webapp/calendar.json for exchange closures and special sessions after 2026. Current-session files are checked after 15:45 IST. Predicted dates are provisional.
- **Historical replay** reconstructs earlier forecasts. Real forward checks require saving before the next open. An unchanged score is a prediction benchmark. No live orders are sent.

The bundled price archive ends on 18 December 2026. Keep webapp/daily.zip compressed. Code can be tracked with Git. The nested ignore file keeps the market archive and personal SQLite log out of Git by default. Check provider terms before publishing data or trained models.

Optional webapp/tools scripts are for research only. Run them from webapp with the original ranker environment. Rebuilding the seed requires both the earlier ranker panel and 38 original NSE files. They are unnecessary for starting the server.



## Reproducing the historical check

From the project root run python webapp/tools/fit.py data to replace the forecast model and python webapp/tools/evaluate_prices.py to update evaluation.json. The 2005–2017 training partition fits the point and direction models. The 2018–2023 validation partition fits error quantiles first and then calibrates probabilities and pooled widths after a three-session gap. Local calibration uses only matured outcomes.

The ten-stock 2025–2026 replay was previously examined and excludes delisted symbols missing from the snapshot. Treat it as exploratory. The probability skill filter was added after reviewing the weak 60/40 calls and yielded zero qualifying calls on this sample. It needs fresh forward validation. Use Tracked to preserve new forecasts. Existing saved forecasts retain their original estimates.

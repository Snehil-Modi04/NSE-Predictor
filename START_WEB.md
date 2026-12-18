# Use the web interface in your existing NSE_Ranker folder

Unzip the update in a separate location. Copy the new **webapp** folder, **NSE_Ranker.code-workspace** and this guide directly into the original project, beside develop.py, predict_day.py and requirements.txt. Keep your current data, .venv, results, reference and .vscode folders. The update supplies no replacements for them. If you already have an unrelated folder named webapp, move the update to a working copy before merging.

Open NSE_Ranker.code-workspace in VS Code. Select the existing Python 3.12 virtual environment. In the terminal at the project root run

~~~bash
source .venv/bin/activate
python webapp/app.py
~~~

Alternatively choose **Open NSE web app** in Run and Debug. The existing project's requirements.txt already covers this update. With a new environment first run python3.12 -m venv .venv and install the existing requirements after activation. No model retraining or fresh holdout evaluation is required.

Visit http://127.0.0.1:8765/. Stop the old standalone server first, or run python webapp/app.py --port 8888. For offline use add --offline. Run the app tests from the ranker root using python -m unittest discover -s webapp/tests -v.

## Data flow

- **Forecast** searches 2,438 symbols in the included price snapshot. Three separate Ridge models estimate raw closing prices one, two and three exchange sessions ahead. Each ± amount is a historically calibrated half-width targeting 80% coverage per horizon. These point estimates were slightly less accurate on the ten-stock historical sample than an unchanged-close baseline. See the Method dialog and evaluation.json. Limited history, low prices, jumps and one-price bars may prevent a forecast.
- **Rankings** shows the five-session cross-sectional ranking. It prefers an optional prepared data/live.parquet snapshot, then your existing results/predictions.parquet, then historical validation replay. Saved scores are read directly. For on-demand scoring the app imports the existing predict_day.py, checks the frozen model hashes and uses results/frozen.json if present, otherwise reference/frozen.json. A prepared snapshot needs the same date, symbol, asset, eligible and feature fields as predict_day.py. The app does not read data/test.parquet or run any training or evaluation command. Dates in the rankings are historical unless you provide fresh ranker inputs. A forecast button opens the corresponding symbol using the latest available price snapshot. Symbols may change over time.
- **Tracked** stores immutable forecast snapshots and compares each one to the actual closing prices as they arrive. If you already tracked stocks in standalone Closebook, stop both servers and copy its local/tracker.sqlite3 into webapp/local/ before first launch. Never overwrite an existing log. Alternatively set the CLOSEBOOK_DB environment variable to the absolute path of your existing log and use only one server at a time.
- **Refresh** checks the official full NSE price file on launch, every 30 minutes while running, and on demand. It updates the price tracker only. It cannot derive the full cross-sectional ranker features from one daily file. For unavailable files use Import NSE CSV in date order. Extend webapp/calendar.json for exchange closures and special sessions after 2026. Current-session files are checked after 15:45 IST. Predicted dates are provisional.
- **Historical replay** reconstructs earlier forecasts. Real forward checks require saving before the next open. An unchanged score is a prediction benchmark. No live orders are sent.

The bundled price archive ends on 18 December 2026. Keep webapp/daily.zip compressed. Code can be tracked with Git. The nested ignore file keeps the market archive and personal SQLite log out of Git by default. Check provider terms before publishing data or trained models.

Optional webapp/tools scripts are for research only. Run them from webapp with the original ranker environment. Rebuilding the seed requires both the earlier ranker panel and 38 original NSE files. They are unnecessary for starting the server.


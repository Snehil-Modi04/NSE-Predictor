# NSE stock ranking · Five-session returns

Which NSE stocks will outperform others over the next five trading sessions? This project compares 11 single-model configurations and 42 ensembles. It uses daily bars through **26 October 2026**. The prediction is a relative score. Its units are neither rupees nor expected returns.

**Start with [the local report](reference/report.html)** in the private ZIP. Open it in a browser and try changing the cost per side. The report, model files and data are local to the private download. The repository includes source code and aggregate results.

## Run in VS Code on a Mac

Extract the ZIP completely. Open the `NSE_Ranker` folder in VS Code. Use a 64-bit CPython 3.12 environment. On Apple Silicon use native arm64 Python. The numerical libraries are in one requirements file. The native OpenMP runtime for LightGBM is a macOS system dependency and may require Homebrew.

```bash
# If Python 3.12 or OpenMP is missing, install it first
brew install python@3.12 libomp
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
python verify_data.py
```

In the Command Palette choose **Python → Select Interpreter** and select `.venv/bin/python`. The included launch configurations use the Python and Python Debugger extensions. The terminal commands also work without those extensions. Avoid running either stage twice in parallel.

### Stage 1 · Train and select

```bash
python develop.py
```

Inspect `results/shortlist.csv`, `results/finalists.csv`, `results/weights.csv` and `results/fold_audit.csv`. Selection ends by writing `results/frozen.json` and the winning models. Run this stage with only `data/train.parquet` and `data/validation.parquet` present if you want a physical holdout. No training step depends on the test file. Use `NSE_THREADS=2 python develop.py` on a laptop if you prefer fewer CPU threads. The broad training comparison consumes the most memory. Close unused notebooks before running it.

### Stage 2 · Score one frozen candidate

```bash
python evaluate.py --final
python report.py
open results/report.html
```

Run only after freezing the decision. The evaluator checks hashes of development inputs, source code and weights. It writes a receipt before loading the test file. An existing receipt prevents automatic repeats and an existing freeze prevents training over the results. If execution fails after the receipt is written, keep the failed run for diagnosis. A deliberate reproduction belongs in another clean working copy. The receipt is a local safeguard and can be bypassed by a person with write access.

`reference/` contains the completed experiment. `results/` and `local_run/` are created locally. The archived test results are already known. Running the experiment again on the same data checks reproducibility. Any changes based on those results need a new future holdout. Review `results/test_metrics.json` for the score and `results/predictions.parquet` for all held-out stock scores, including signals without realised outcomes.

### Inspect a saved model without fitting again

```bash
python predict_day.py data/validation.parquet 2023-12-01
```

This example scores one historical day with the bundled model. Use `--model results` after a local run. For fresh observations, supply one complete trade-date cross-section with `date` (Arrow date32), `symbol`, `asset`, `eligible` and the `INPUT` fields listed in `panel.py`. The script reads no targets. Scores depend on the entire eligible cross-section. Supply precomputed features using the same units and definitions as the training data. It does not download prices, generate orders or offer a live execution service.

## What happened in the reference run?

Mean daily Rank IC is Spearman correlation between the predicted stock ordering and the observed five-session return ordering. Higher is better. A score of 0.08 does not imply an 8% return. All comparisons use the same screened stocks and dates.

| Finalist on 2021–2023 validation | Mean IC | Top 20 approximate net bp per five sessions at 20 bp per side |
| --- | ---: | ---: |
| Eight-input Ridge stack | **0.08092** | 41.29 |
| LightGBM with market context | 0.07986 | **58.78** |
| Performance-weighted ranks | 0.07848 | 44.78 |
| Equal-weighted ranks | 0.07832 | 45.75 |

The stack won on rank order. Its gain over LightGBM was 0.00106. An approximate paired 95% interval of −0.00075 to 0.00288 includes zero. The single model ranked slightly better in 2023. A top-20 trading objective would require a separate selection exercise and fresh unseen data. The reference procedure did not replace the winner after inspecting returns.

**Test results for the frozen stack only.** There were 896,369 observed returns on 693 dates, from 1 January 2024 through 15 October 2026. Mean daily IC was **0.07908** with a ten-lag Newey–West interval of about 0.06541 to 0.09275. 562 dates had positive IC. Annual means were 0.08660 in 2024, 0.08427 in 2025 and 0.06283 in partial 2026. The interval measures sampling uncertainty in the daily sequence. It cannot correct historical data errors or repeated hypothesis testing.

The illustrative basket averaged **+56.67 bp gross**, **+19.53 bp** at 20 bp per side and **−36.17 bp** at 50 bp per side across 138 rebalances. The maximum drawdown measured at rebalances in the 20 bp scenario was **24.49%**. The gross eligible universe averaged +17.62 bp before costs, without a comparable turnover adjustment. The basket results alone do not establish excess profits. Read the assumptions in [METHODS.md](METHODS.md).

## GitHub

The private package includes all three datasets and trained weights. The training file alone exceeds GitHub's normal 100 MiB file limit. This distribution has a `.gitignore` to keep data, models, daily outputs, virtual environments and local runs private. The default Git view includes the code, aggregate reference statistics, checksums, tests, configuration and documentation. Review the staged file list before publishing. Git LFS changes storage mechanics only. Verify exchange and upstream redistribution rights before sharing data, models or derived outputs.

```bash
git init
git add .
git diff --cached --name-only
git status --short
```

A user who clones a code-only repository must obtain authorised copies of the three files in `data/`, or rebuild from the same master as described in the methods. Avoid committing the ZIP. No GitHub upload or external publication is performed by this project.

- [GitHub large-file limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)
- [NSE data-sharing policy](https://www.nseindia.com/static/market-data/nse-data-policy)
- [LightGBM installation](https://lightgbm.readthedocs.io/en/latest/Installation-Guide.html)
- [Scikit-learn stacking notes](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.StackingRegressor.html)


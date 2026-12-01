# SILLAGE M3 — combined three-block experiment

Independent experiment. This directory can be extracted separately from the team repository. The source CSV is read only.

## Run on Windows Git Bash (Python 3.12)

From the extracted folder:

```bash
py -3.12 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe benchmark_m3_combine.py \
  --input "/c/Users/chadh/Projects/Givaudan/example-rag-social/sillage-ml/m3_forecasting/data/processed/m3_30_foods_geo_2019_2026.csv" \
  --out "/c/Users/chadh/Projects/Givaudan/SILLAGE_M3_FINAL_RESULTS" \
  --date-col period_start --value-col value \
  --group-cols "topic_id,country_iso2"
```

## What it does

- Benchmarks Last Value, Seasonal Naive 12, Rolling Mean 3, Rolling Trend 3, original HistGradientBoosting, three-block HistGradientBoosting and a validation-selected convex blend of Last Value, Rolling Mean 3 and one ML model.
- Three *non-overlapping* 3-month blocks relative to month t: recent t-1..t-3, middle t-4..t-6, older t-7..t-9. Predictors include block means, velocity and acceleration. This is distinct from the 12-month seasonal lag.
- Chronological **train / validation / held-out test** partitions; default validation 12 months immediately before the final 12 test months. All model/weight selection uses **validation only**. Refit ML models on train + validation to evaluate the final test once.
- Comparison is fair: all models use the same eligible rows (12-month seasonal history and three complete 3-month blocks). Any missing calendar month is left missing, not quietly skipped.
- A test prediction for month t may use the observed value of month t-1 (one-step-ahead rolling operation). It is *not* a 12-month-ahead forecast or fully retrained monthly backtest.
- By default removes `is_synthetic=true` rows and fails if missing or unrecognized flags; flag labeling alone is NOT external-source rights verification.

## Output files

- `metrics_validation.csv`: development split errors
- `metrics_test.csv`: untouched holdout comparison
- `metrics_by_group_test.csv`: concept × country quality
- `predictions_validation.csv`, `predictions_test.csv`
- `ml_original.joblib`, `ml_three_blocks.joblib`: fitted on train + validation
- `manifest_final.json`: splits, features, source fingerprint, flags, selected weight, limitations

## Important

- The ML is a simple tabular gradient booster, **not** a validated trend-emergence classifier.
- Do not select the winner based on the test; if results are disappointing, report them and design a future experiment with a new held-out period.
- Results may differ from previous benchmark because a 12-month validation interval has been added and ML is refit on train + validation before final test.
- Input dataset is not included. Nothing is sent to a third party.

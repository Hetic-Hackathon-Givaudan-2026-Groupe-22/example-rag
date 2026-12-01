#!/usr/bin/env python3
"""Independent SILLAGE M3 benchmark, one-month-ahead, monthly panels.

All predictors for month t are built from observed months <= t-1.
Test is the last N calendar months; each forecast at t may use t-1 actuals.
This is a walk-forward ONE-STEP operational evaluation with a fixed ML model,
NOT a multi-step forecast with unknown future observations.
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder
from sklearn.metrics import mean_absolute_error, mean_squared_error

DATE_NAMES = ('date', 'period', 'period_month', 'year_month', 'month_date', 'timestamp', 'time', 'ds')
VALUE_NAMES = ('value', 'trend_index', 'index', 'score', 'normalized_score', 'normalized_value',
               'interest', 'trend_score', 'y', 'target', 'signal', 'signal_value', 'popularity')
GROUP_HINTS = ('concept', 'food', 'ingredient', 'keyword', 'topic', 'trend', 'flavor', 'flavour',
               'geo', 'market', 'country', 'region', 'pays', 'marche')


def guess_column(columns, candidates):
    lookup = {str(c).strip().lower(): c for c in columns}
    for name in candidates:
        if name in lookup:
            return lookup[name]
    return None


def load_input(path, date_col, value_col, groups):
    frame = pd.read_csv(path, sep=None, engine='python', encoding='utf-8-sig')
    frame.columns = [str(c).strip() for c in frame.columns]
    if frame.empty:
        raise ValueError('CSV is empty')
    if date_col is None:
        date_col = guess_column(frame.columns, DATE_NAMES)
    if date_col is None and {'year', 'month'}.issubset({c.lower() for c in frame.columns}):
        year = guess_column(frame.columns, ['year'])
        month = guess_column(frame.columns, ['month'])
        frame['__month_date'] = pd.to_datetime(dict(year=pd.to_numeric(frame[year], errors='coerce'),
                                                     month=pd.to_numeric(frame[month], errors='coerce'), day=1),
                                               errors='coerce')
        date_col = '__month_date'
    if value_col is None:
        value_col = guess_column(frame.columns, VALUE_NAMES)
    if groups is None:
        groups = [col for col in frame.columns if any(col.lower() == h or col.lower().startswith(h + '_')
                  for h in GROUP_HINTS)]
        # Avoid unnecessary synonyms/grouping by multiple redundant columns only if user explicitly selects.
    if date_col not in frame.columns or value_col not in frame.columns:
        raise ValueError(f'Could not detect date/value columns. Found: {list(frame.columns)}. '
                         'Specify --date-col, --value-col and --group-cols explicitly.')
    for g in groups:
        if g not in frame.columns:
            raise ValueError(f'Unknown group column: {g}. Available: {list(frame.columns)}')
    if date_col in groups or value_col in groups:
        raise ValueError('Date and target columns cannot be grouping columns')
    out = frame[[date_col, value_col] + groups].copy()
    out.rename(columns={date_col: 'date', value_col: 'value'}, inplace=True)
    out['date'] = pd.to_datetime(out['date'], errors='coerce')
    out['value'] = pd.to_numeric(out['value'], errors='coerce')
    if out['date'].isna().any() or out['value'].isna().any():
        raise ValueError(f'Unparseable date or numeric value: date={out.date.isna().sum()}, '
                         f'value={out.value.isna().sum()}. No implicit target imputation.')
    out['date'] = out['date'].dt.to_period('M').dt.to_timestamp()
    for g in groups:
        if out[g].isna().any():
            raise ValueError(f'Missing group identifiers in {g}; clean input first')
        out[g] = out[g].astype(str)
    keys = groups + ['date']
    dupes = out.duplicated(keys, keep=False)
    if dupes.any():
        raise ValueError(f'{dupes.sum()} duplicate rows on {keys}; aggregate deliberately first. '
                         f'Example: {out.loc[dupes, keys].head(3).to_dict("records")}')
    return out, {'date_col': date_col, 'value_col': value_col, 'group_cols': groups,
                 'source_rows': int(len(frame))}


def make_features(raw, groups):
    # Reindex each series on an uninterrupted monthly grid; missing periods stay NaN.
    # A 3-month window means 3 calendar months, NOT 3 arbitrary sampled rows.
    pieces = []
    keys = groups if groups else ['__one_series']
    base = raw.copy()
    if not groups:
        base['__one_series'] = 'all'
    group_arg = keys[0] if len(keys) == 1 else keys
    for group_id, subset in base.groupby(group_arg, sort=False):
        subset = subset.sort_values('date').set_index('date')
        grid = pd.date_range(subset.index.min(), subset.index.max(), freq='MS')
        chunk = subset.reindex(grid)
        chunk.index.name = 'date'
        if not isinstance(group_id, tuple):
            group_id = (group_id,)
        for g, value in zip(keys, group_id):
            chunk[g] = str(value)
        chunk['observed'] = chunk['value'].notna()
        lag1 = chunk['value'].shift(1)
        chunk['last_value'] = lag1
        chunk['seasonal_naive_12'] = chunk['value'].shift(12)
        for n in [1, 2, 3, 6, 12]:
            chunk[f'lag_{n}'] = chunk['value'].shift(n)
        # shift(1) prevents the target month from entering a rolling statistic.
        hist = chunk['value'].shift(1)
        for w in [3, 6, 12]:
            chunk[f'roll_mean_{w}'] = hist.rolling(w, min_periods=w).mean()
            chunk[f'roll_std_{w}'] = hist.rolling(w, min_periods=w).std(ddof=0)
        # OLS slope for equally spaced last 3 points, x = [0,1,2].
        # Equivalent to (most_recent - oldest) / 2.
        chunk['roll_slope_3'] = (chunk['lag_1'] - chunk['lag_3']) / 2
        chunk['rolling_trend_3'] = chunk['roll_mean_3'] + 2 * chunk['roll_slope_3']
        chunk['month'] = chunk.index.month
        chunk['month_sin'] = np.sin(2 * np.pi * chunk['month'] / 12)
        chunk['month_cos'] = np.cos(2 * np.pi * chunk['month'] / 12)
        pieces.append(chunk.reset_index())
    panel = pd.concat(pieces, ignore_index=True)
    if not groups:
        panel.drop(columns=['__one_series'], inplace=True)
    # Fair common evaluation: all 4 forecasts must be available, and target observed.
    panel['eligible'] = panel[['value', 'last_value', 'seasonal_naive_12',
                               'roll_mean_3', 'rolling_trend_3']].notna().all(axis=1)
    return panel


def scores(truth, pred):
    return {'n': int(len(truth)), 'MAE': float(mean_absolute_error(truth, pred)),
            'RMSE': float(np.sqrt(mean_squared_error(truth, pred)))}


def run(args):
    src = Path(args.input).expanduser().resolve()
    outdir = Path(args.out).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f'Input not found: {src}')
    groups = None if args.group_cols is None else [x.strip() for x in args.group_cols.split(',') if x.strip()]
    raw, schema = load_input(src, args.date_col, args.value_col, groups)
    groups = schema['group_cols']
    panel = make_features(raw, groups)
    observed = panel.loc[panel['observed']]
    final_month = observed['date'].max()
    test_start = final_month - pd.DateOffset(months=args.test_months - 1)
    valid = panel.loc[panel['eligible']].copy()
    train = valid.loc[valid['date'] < test_start].copy()
    test = valid.loc[valid['date'] >= test_start].copy()
    if len(train) < 30 or len(test) < 1:
        raise ValueError(f'Not enough complete observations: train={len(train)}, test={len(test)}. '
                         f'Test starts {test_start.date()}. Try --test-months 6 or check panel continuity.')
    features = ['lag_1', 'lag_2', 'lag_3', 'lag_6', 'lag_12', 'roll_mean_3',
                'roll_std_3', 'roll_mean_6', 'roll_std_6', 'roll_mean_12',
                'roll_std_12', 'roll_slope_3', 'month_sin', 'month_cos']
    # include IDs only as categories: never use time t's current target.
    numeric = features
    transformers = [('numeric', SimpleImputer(strategy='median'), numeric)]
    if groups:
        transformers.append(('categorical', OrdinalEncoder(handle_unknown='use_encoded_value', unknown_value=-1), groups))
    preprocess = ColumnTransformer(transformers=transformers, remainder='drop')
    model = Pipeline([('preprocess', preprocess), ('estimator', HistGradientBoostingRegressor(
        max_iter=160, max_leaf_nodes=15, learning_rate=0.06, l2_regularization=0.1,
        random_state=42))])
    model.fit(train[features + groups], train['value'])
    predictions = test[groups + ['date', 'value', 'last_value', 'seasonal_naive_12',
                                  'roll_mean_3', 'rolling_trend_3']].copy()
    predictions['hist_gradient_boosting'] = model.predict(test[features + groups])
    predictions['date'] = predictions['date'].dt.strftime('%Y-%m-%d')
    names = ['last_value', 'seasonal_naive_12', 'roll_mean_3',
             'rolling_trend_3', 'hist_gradient_boosting']
    metrics = [{'model': name, **scores(predictions['value'], predictions[name])}
               for name in names]
    metrics_frame = pd.DataFrame(metrics).sort_values('MAE')
    group_metrics = []
    if groups:
        groupby_arg = groups[0] if len(groups) == 1 else groups
        for key, frame in predictions.groupby(groupby_arg, sort=True):
            if not isinstance(key, tuple):
                key = (key,)
            for name in names:
                group_metrics.append({**dict(zip(groups, key)), 'model': name,
                                      **scores(frame['value'], frame[name])})
    outdir.mkdir(parents=True, exist_ok=True)
    metrics_frame.to_csv(outdir / 'metrics_overall.csv', index=False)
    predictions.to_csv(outdir / 'predictions_test.csv', index=False)
    if group_metrics:
        pd.DataFrame(group_metrics).to_csv(outdir / 'metrics_by_group.csv', index=False)
    joblib.dump(model, outdir / 'hist_gradient_boosting.joblib')
    manifest = {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'source_path': str(src), 'schema': schema,
        'test_start': str(test_start.date()), 'test_end': str(final_month.date()),
        'test_months': args.test_months, 'train_rows': len(train), 'test_rows': len(test),
        'observed_rows': len(observed), 'eligible_rows': len(valid),
        'model_features': features + groups,
        'python': platform.python_version(), 'pandas': pd.__version__,
        'numpy': np.__version__, 'sklearn': sklearn.__version__,
        'evaluation': 'fixed-model, expanding-information one-step-ahead rolling calendar predictions',
        'data_leakage_note': 'All features for target month t use only values through t-1. '
                             'Test-month actual values may become available for forecasting later test months. '
                             'No future target used in training or predictors.',
        'fair_comparison': 'Shared eligible rows require 12-month seasonal history and complete three-month window.',
        'limitations': ['This is not a recursive 3-month-ahead forecast.',
                        'Monthly indices can be normalized differently across series/sources.',
                        'No permission to train or reuse external data is asserted.',
                        'A fixed time split does not establish generalization across all possible periods.',
                        'The saved ML model is fitted only on the training period.']}
    with (outdir / 'manifest.json').open('w', encoding='utf-8') as handle:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
    print('\nSILLAGE M3 — 1-month-ahead benchmark (3-month rolling window)')
    print(f'Data: {len(raw):,} observations | complete: {len(valid):,} | train: {len(train):,} | test: {len(test):,}')
    print(f'Test: {test_start:%Y-%m} through {final_month:%Y-%m} | groups: {groups or "single series"}')
    print(metrics_frame.to_string(index=False, float_format=lambda x: f'{x:.5f}'))
    print(f'\nSaved to: {outdir}')
    print('Note: 1-month-ahead evaluation; predictions may use previous test-month ACTUAL observations.')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('--input', required=True, help='Path to source monthly CSV')
    p.add_argument('--out', required=True, help='Independent output directory')
    p.add_argument('--date-col', help='CSV date column (automatic for common names)')
    p.add_argument('--value-col', help='CSV numeric target column (automatic for common names)')
    p.add_argument('--group-cols', help='Comma-separated panel ID columns, e.g. concept,geo; empty string for one series')
    p.add_argument('--test-months', type=int, default=12, help='Hold out last N calendar months')
    args = p.parse_args()
    if args.test_months < 1:
        p.error('--test-months must be >= 1')
    try:
        run(args)
    except (FileNotFoundError, ValueError, KeyError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()

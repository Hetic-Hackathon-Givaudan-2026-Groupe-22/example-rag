#!/usr/bin/env python3
"""SILLAGE M3: leakage-safe monthly benchmark with 3x3 rolling blocks and validation-only blending.

Run with Python 3.12. Does not write to the group repository.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder
from sklearn.metrics import mean_absolute_error, mean_squared_error
from benchmark_m3_rolling3 import load_input, make_features

BASE_FEATURES = ['lag_1','lag_2','lag_3','lag_6','lag_12', 'roll_mean_3','roll_std_3',
                 'roll_mean_6','roll_std_6','roll_mean_12','roll_std_12', 'roll_slope_3',
                 'month_sin','month_cos']
NEW_FEATURES = ['block_mean_recent','block_mean_middle','block_mean_older',
                'block_velocity_recent','block_velocity_prior','block_acceleration',
                'block_ratio_recent', 'block_relative_acceleration']
BASELINES = ['last_value','seasonal_naive_12','roll_mean_3','rolling_trend_3']
PREDICTIONS = BASELINES + ['ml_original','ml_three_blocks','validation_blend']

def add_blocks(panel, groups):
    result = panel.copy()
    keys = groups or ['__single']
    if not groups:
        result['__single'] = 'only'
    groupby = keys[0] if len(keys)==1 else keys
    grouped = result.groupby(groupby, sort=False, dropna=False)
    for lag in [4,5,7,8,9]:
        result[f'lag_{lag}'] = grouped['value'].shift(lag)
    result['block_mean_recent'] = (result.lag_1+result.lag_2+result.lag_3)/3
    result['block_mean_middle'] = (result.lag_4+result.lag_5+result.lag_6)/3
    result['block_mean_older'] = (result.lag_7+result.lag_8+result.lag_9)/3
    result['block_velocity_recent'] = result.block_mean_recent-result.block_mean_middle
    result['block_velocity_prior'] = result.block_mean_middle-result.block_mean_older
    result['block_acceleration'] = result.block_velocity_recent-result.block_velocity_prior
    result['block_ratio_recent'] = (result.block_mean_recent+1)/(result.block_mean_middle+1)
    result['block_relative_acceleration'] = result.block_acceleration/(result.block_mean_older.abs()+1)
    if not groups:
        result.drop(columns=['__single'], inplace=True)
    result['eligible'] = (result['eligible'] & result[NEW_FEATURES].notna().all(axis=1))
    return result

def filter_synthetic(src, raw, schema, policy):
    full = pd.read_csv(src, sep=None, engine='python', encoding='utf-8-sig')
    counts = {'source_rows': int(len(full)), 'synthetic_column_present': 'is_synthetic' in full.columns}
    if 'is_synthetic' not in full.columns:
        if policy == 'require-real':
            raise ValueError('Column is_synthetic missing: cannot establish real-only dataset')
        counts['synthetic_status'] = 'UNKNOWN; not filtered'
        return raw, counts
    flags = full['is_synthetic'].astype('string').str.strip().str.lower()
    valid_true = {'true','1','yes','y','vrai'}
    valid_false = {'false','0','no','n','faux'}
    unknown = ~flags.isin(valid_true | valid_false)
    counts['synthetic_rows'] = int(flags.isin(valid_true).sum())
    counts['non_synthetic_rows'] = int(flags.isin(valid_false).sum())
    counts['unknown_flag_rows'] = int(unknown.sum())
    if unknown.any():
        raise ValueError('Unknown/missing is_synthetic flags. Review source before training.')
    if policy == 'include':
        counts['synthetic_status'] = 'INCLUDED (explicit request)'
        return raw, counts
    if policy == 'require-real' or policy == 'exclude':
        keys = schema['group_cols']
        full['date'] = pd.to_datetime(full[schema['date_col']], errors='coerce').dt.to_period('M').dt.to_timestamp()
        meta = full[keys + ['date']].copy()
        for g in keys: meta[g] = meta[g].astype(str)
        meta['_keep'] = flags.isin(valid_false).to_numpy()
        merged = raw.merge(meta, on=keys + ['date'], how='left', validate='one_to_one')
        if merged['_keep'].isna().any():
            raise ValueError('Cannot align synthetic flags with series/date identifiers')
        kept = merged.loc[merged['_keep'], raw.columns].copy()
        counts['synthetic_status'] = 'EXCLUDED'
        counts['kept_rows'] = int(len(kept))
        if not len(kept):
            raise ValueError('No non-synthetic rows remain. Cannot run real-data benchmark.')
        return kept, counts
    raise ValueError('Invalid synthetic policy')

def model(features, groups):
    trans = [('numeric', SimpleImputer(strategy='median'), features)]
    if groups:
        trans.append(('category', OrdinalEncoder(handle_unknown='use_encoded_value', unknown_value=-1), groups))
    return Pipeline([('transform', ColumnTransformer(trans, remainder='drop')),
        ('fit', HistGradientBoostingRegressor(max_iter=160,max_leaf_nodes=15,
                learning_rate=.06,l2_regularization=.1,random_state=42))])

def score(y,p):
    return {'n':int(len(y)), 'MAE':float(mean_absolute_error(y,p)),
            'RMSE':float(np.sqrt(mean_squared_error(y,p)))}

def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()

def select_blend(validation):
    # Search convex weights on validation ONLY. No test result influences selection.
    # Benchmark can choose a simple baseline if it is better.
    choices=[]
    for candidate in ('ml_original','ml_three_blocks'):
        for ml_steps in range(11):
            for mean_steps in range(11-ml_steps):
                ml_w=ml_steps/10
                mean_w=mean_steps/10
                last_w=1-ml_w-mean_w
                pred=(last_w*validation.last_value + mean_w*validation.roll_mean_3
                      + ml_w*validation[candidate])
                choices.append((float(mean_absolute_error(validation.value,pred)),
                                candidate,float(ml_w),float(mean_w),float(last_w)))
    choices.sort(key=lambda t:(round(t[0],12),t[2]+t[3],t[2],t[1]))
    best=choices[0]
    return {'validation_MAE':best[0], 'ml_component':best[1],
            'ml_weight':best[2], 'rolling_mean_3_weight':best[3],
            'last_value_weight':best[4]}

def run(a):
    src=Path(a.input).expanduser().resolve();out=Path(a.out).expanduser().resolve()
    if not src.is_file():raise FileNotFoundError(src)
    # Never overwrite or write inside input/repository tree.
    if out == src.parent or src.parent in out.parents:
        raise ValueError('Output must be outside the dataset/repository directory')
    groups=[x.strip() for x in a.group_cols.split(',') if x.strip()]
    raw, schema=load_input(src,a.date_col,a.value_col,groups)
    raw, provenance=filter_synthetic(src,raw,schema,a.synthetic_policy)
    panel=add_blocks(make_features(raw,groups),groups)
    observed=panel.loc[panel.observed]
    end=observed.date.max()
    test_start=end-pd.DateOffset(months=a.test_months-1)
    val_start=test_start-pd.DateOffset(months=a.validation_months)
    eligible=panel.loc[panel.eligible].copy()
    train=eligible.loc[eligible.date<val_start].copy()
    val=eligible.loc[(eligible.date>=val_start)&(eligible.date<test_start)].copy()
    test=eligible.loc[eligible.date>=test_start].copy()
    if min(len(train),len(val),len(test))<1 or len(train)<30:
        raise ValueError(f'Insufficient chronological rows: train={len(train)} validation={len(val)} test={len(test)}')
    all_features=BASE_FEATURES+NEW_FEATURES
    val_preds=val[groups+['date','value']+BASELINES].copy()
    fitted_before_validation={}
    for name,features in [('ml_original',BASE_FEATURES),('ml_three_blocks',all_features)]:
        m=model(features,groups)
        m.fit(train[features+groups],train.value)
        val_preds[name]=m.predict(val[features+groups])
        fitted_before_validation[name]=m
    decision=select_blend(val_preds)
    weight=decision['ml_weight']
    mean_weight=decision['rolling_mean_3_weight']
    last_weight=decision['last_value_weight']
    candidate=decision['ml_component']
    val_preds['validation_blend']=(last_weight*val_preds.last_value + mean_weight*val_preds.roll_mean_3 + weight*val_preds[candidate])
    train_val=pd.concat([train,val],ignore_index=True)
    predictions=test[groups+['date','value']+BASELINES].copy()
    for name,features in [('ml_original',BASE_FEATURES),('ml_three_blocks',all_features)]:
        m=model(features,groups)
        m.fit(train_val[features+groups],train_val.value)
        predictions[name]=m.predict(test[features+groups])
        fitted_before_validation[name]=m
    predictions['validation_blend']=(last_weight*predictions.last_value + mean_weight*predictions.roll_mean_3 + weight*predictions[candidate])
    test_metrics=pd.DataFrame([{'model':n, **score(predictions.value,predictions[n])} for n in PREDICTIONS]).sort_values('MAE')
    val_metrics=pd.DataFrame([{'model':n, **score(val_preds.value,val_preds[n])} for n in PREDICTIONS]).sort_values('MAE')
    grouped=[]
    for key,fr in predictions.groupby(groups if len(groups)>1 else groups[0],sort=True):
        if not isinstance(key,tuple):key=(key,)
        for name in PREDICTIONS:
            grouped.append({**dict(zip(groups,key)),'model':name, **score(fr.value,fr[name])})
    out.mkdir(parents=True,exist_ok=True)
    predictions.date=predictions.date.dt.strftime('%Y-%m-%d')
    val_preds.date=val_preds.date.dt.strftime('%Y-%m-%d')
    test_metrics.to_csv(out/'metrics_test.csv',index=False)
    val_metrics.to_csv(out/'metrics_validation.csv',index=False)
    predictions.to_csv(out/'predictions_test.csv',index=False)
    val_preds.to_csv(out/'predictions_validation.csv',index=False)
    pd.DataFrame(grouped).to_csv(out/'metrics_by_group_test.csv',index=False)
    joblib.dump(fitted_before_validation['ml_original'],out/'ml_original.joblib')
    joblib.dump(fitted_before_validation['ml_three_blocks'],out/'ml_three_blocks.joblib')
    manifest={'timestamp_utc':datetime.now(timezone.utc).isoformat(), 'source_path':str(src),
        'source_sha256':sha256(src),'source_schema':schema,'provenance':provenance,
        'train_rows':len(train),'validation_rows':len(val),'test_rows':len(test),
        'train_end':str((val_start-pd.DateOffset(months=1)).date()),
        'validation_start':str(val_start.date()),'validation_end':str((test_start-pd.DateOffset(months=1)).date()),
        'test_start':str(test_start.date()),'test_end':str(end.date()),
        'original_features':BASE_FEATURES,'enhanced_features':all_features,
        'blend_chosen_on_validation':decision,
        'test_selection_policy':'Never choose weights/model using held-out test metrics',
        'model_refit':'Refit on train + validation only, before predicting test',
        'evaluation':'one-month-ahead with observed t-1, fixed ML parameters, fixed fitted model across test',
        'leakage_guard':'all predictors for month t depend only on t-1 or earlier',
        'python':platform.python_version(),'pandas':pd.__version__,'numpy':np.__version__,'sklearn':sklearn.__version__,
        'limitations':['Test month t+1 may use ACTUAL t; not recursive multi-month forecast',
                       'One test period; not an exhaustive walk-forward re-training backtest',
                       'Group identifiers are encoded as ordinal categories; categorical ordinality is an approximation',
                       'A global mean score can hide differences by concept and geography',
                       'Synthetic flags and origin are not a license to train on external sources',
                       'An improved MAE/RMSE does not establish early trend-detection skill']}
    with (out/'manifest_final.json').open('w',encoding='utf-8') as f:json.dump(manifest,f,indent=2,ensure_ascii=False)
    print('\nSILLAGE M3 — COMBINED, leakage-safe test')
    print('Rows:',len(raw),'train:',len(train),'validation:',len(val),'test:',len(test))
    print('Dates: validation',str(val_start.date()),'to',str((test_start-pd.DateOffset(months=1)).date()),'| test',str(test_start.date()),'to',str(end.date()))
    print('Blend selected using validation ONLY:',decision)
    print('\nVALIDATION\n',val_metrics.to_string(index=False,float_format=lambda v:f'{v:.4f}'))
    print('\nHELD-OUT TEST\n',test_metrics.to_string(index=False,float_format=lambda v:f'{v:.4f}'))
    print('\nOutputs:',out)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True)
    p.add_argument('--out',required=True)
    p.add_argument('--date-col',default='period_start')
    p.add_argument('--value-col',default='value')
    p.add_argument('--group-cols',default='topic_id,country_iso2')
    p.add_argument('--test-months',type=int,default=12)
    p.add_argument('--validation-months',type=int,default=12)
    p.add_argument('--synthetic-policy',choices=['exclude','include','require-real'],default='require-real',
                   help='Default requires explicit non-synthetic flags; exclude them from training')
    a=p.parse_args()
    if a.test_months<1 or a.validation_months<1:p.error('months must be positive')
    try:run(a)
    except (ValueError,FileNotFoundError,KeyError) as e:
        print('ERROR:',e,file=sys.stderr);sys.exit(2)
if __name__=='__main__':main()

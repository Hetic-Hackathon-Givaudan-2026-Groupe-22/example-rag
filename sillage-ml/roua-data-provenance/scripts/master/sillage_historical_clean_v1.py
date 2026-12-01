#!/usr/bin/env python3
"""SILLAGE historical candidates normalization (non-destructive).

Reads verified pipeline snapshots from SILLAGE_DATA_MASTER_V1; creates a NEW run
in 03_clean/historical_signals. Original CSVs are never modified. No Git, model,
network, or merging of Google Trends with Wikimedia. Python 3.12 stdlib only.
"""
from __future__ import annotations
import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from uuid import uuid4

GT = Path('02_staging/google_trends/legacy_m3/m3_30_foods_geo_2019_2026.csv')
WP = Path('01_raw/legacy_snapshots/wikimedia/LOT02__wikipedia_attention_documentaire_2019_2026.csv')
REQUIRED = {
    'google_trends': {'topic_id','country_iso2','period_start','value','normalization_scope_id','frequency','source','is_synthetic'},
    'wikimedia': {'observation_id','topic_id','wiki_project','period_start','value','source','frequency','is_synthetic'},
}
COLUMNS = ['source_family','source_row','observation_id','topic_id','country_iso2','wiki_project','period_start','period_end',
           'value','unit','metric','frequency','source','normalization_scope_id','source_url','page_url','query_original',
           'raw_file','is_synthetic','quality_flags','dataset_partition','license','qa_status','qa_reasons']
NULLS = {'','null','none','nan','na','n/a'}

def sha256(p:Path) -> str:
    h=hashlib.sha256()
    with p.open('rb') as f:
        for part in iter(lambda:f.read(2**20),b''):h.update(part)
    return h.hexdigest()

def month(v:str) -> str | None:
    v=(v or '').strip()
    if not re.fullmatch(r'\d{4}-\d{2}(?:-\d{2})?',v):return None
    try:d=dt.date.fromisoformat(v+'-01' if len(v)==7 else v)
    except ValueError:return None
    return d.isoformat() if d.day==1 else None

def parse_number(v):
    t=str(v or '').strip()
    if not t or t.lower() in NULLS:return None
    try:x=float(t)
    except ValueError:return None
    return x if math.isfinite(x) else None

def quality_flags_nonempty(v):
    return (v or '').strip().lower() not in {'','[]','null','none','nan'}

def run_file(kind:str,path:Path,out:Path) -> dict:
    if not path.is_file():raise FileNotFoundError(f'Archive absente : {path}')
    tmp=[];keys=collections.defaultdict(list)
    summary={'source':str(path),'source_sha256':sha256(path),'rows':0,'topic_ids':set(),'projects':set(),
             'markets':set(),'period_min':None,'period_max':None,'statuses':{},'reason_counts':{},'duplicate_keys':0}
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        rdr=csv.DictReader(f)
        fields=set(rdr.fieldnames or ())
        missing=REQUIRED[kind]-fields
        if missing:raise ValueError(f'Colonnes requises absentes dans {path}: {sorted(missing)}')
        for n,raw in enumerate(rdr,start=2):
            if None in raw:raise ValueError(f'Ligne {n}: colonnes en surnombre dans {path}')
            r={k:(raw.get(k) or '').strip() for k in COLUMNS}
            r['source_family']=kind;r['source_row']=str(n)
            reasons=[]; fatal=[]
            topic=r['topic_id'];date=month(r['period_start']);num=parse_number(r['value'])
            if not topic:fatal.append('MISSING_TOPIC_ID')
            if not date:fatal.append('BAD_MONTH_DATE')
            else:
                r['period_start']=date
                if not ('2019-01-01'<=date<='2026-12-01'):
                    reasons.append('OUTSIDE_2019_2026_WINDOW')
                summary['period_min']=min(summary['period_min'],date) if summary['period_min'] else date
                summary['period_max']=max(summary['period_max'],date) if summary['period_max'] else date
            if num is None:fatal.append('INVALID_OR_MISSING_VALUE')
            else:r['value']=format(num,'.15g')
            if (r['frequency'] or '').lower() != 'monthly':fatal.append('NOT_MONTHLY')
            if (r['is_synthetic'] or '').lower() not in {'false','0','no'}:
                reasons.append('SYNTHETIC_OR_UNVERIFIED_FLAG')
            if quality_flags_nonempty(r['quality_flags']):reasons.append('QUALITY_FLAGS_PRESENT')
            if kind=='google_trends':
                if not r['country_iso2']:fatal.append('NO_GEO_DECLARED')
                if not r['normalization_scope_id']:reasons.append('MISSING_NORMALIZATION_SCOPE')
                key=(topic,r['country_iso2'],date,r['normalization_scope_id'],r['source'])
            else:
                # Wiki language/project != country. Preserve blank country_iso2.
                if not r['wiki_project']:fatal.append('MISSING_WIKI_PROJECT')
                if r['country_iso2']:reasons.append('WIKIPEDIA_COUNTRY_FIELD_NEEDS_VERIFICATION')
                if not r['observation_id']:fatal.append('MISSING_OBSERVATION_ID')
                key=(r['observation_id'],)
            if all(key):keys[key].append(len(tmp))
            tmp.append((r,reasons,fatal))
            summary['rows']+=1
            if topic:summary['topic_ids'].add(topic)
            if r['country_iso2']:summary['markets'].add(r['country_iso2'])
            if r['wiki_project']:summary['projects'].add(r['wiki_project'])
    duplicated=set()
    for ks,indices in keys.items():
        if len(indices)>1:
            duplicated.update(indices)
            summary['duplicate_keys']+=len(indices)-1
    status_counts=collections.Counter();why=collections.Counter()
    clean=out/f'{kind}_normalized_candidates.csv'
    review=out/f'{kind}_review_or_quarantine.csv'
    # Write independent tables; no join, no deduplication, no file replacement.
    with clean.open('x',encoding='utf-8-sig',newline='') as f1, review.open('x',encoding='utf-8-sig',newline='') as f2:
        w1=csv.DictWriter(f1,fieldnames=COLUMNS);w2=csv.DictWriter(f2,fieldnames=COLUMNS)
        w1.writeheader();w2.writeheader()
        for i,(row,reasons,fatal) in enumerate(tmp):
            if i in duplicated:reasons.append('DUPLICATE_KEY_REVIEW')
            status='QUARANTINED' if fatal else 'NEEDS_REVIEW' if reasons else 'NORMALIZED_CANDIDATE'
            all_reasons=sorted(set(fatal+reasons))
            row['qa_status']=status;row['qa_reasons']='|'.join(all_reasons)
            (w1 if status=='NORMALIZED_CANDIDATE' else w2).writerow(row)
            status_counts[status]+=1;why.update(all_reasons)
    summary['statuses']=dict(status_counts)
    summary['reason_counts']=dict(why)
    for k in ['topic_ids','projects','markets']:
        summary[k+'_count']=len(summary[k]);summary[k]=sorted(summary[k])
    summary['outputs']={'normalized_candidates':clean.name,'review_or_quarantine':review.name}
    return summary

def main()->int:
    p=argparse.ArgumentParser()
    p.add_argument('--master',type=Path,default=Path(__file__).resolve().parents[1])
    args=p.parse_args();root=args.master.resolve()
    file_map={'google_trends':root/GT,'wikimedia':root/WP}
    for source in file_map.values():
        if not source.is_file():
            print(f'ERREUR: source absente : {source}',file=sys.stderr);return 2
    timestamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    output=root/'03_clean'/'historical_signals'/f'run_{timestamp}_{uuid4().hex[:6]}'
    output.mkdir(parents=True,exist_ok=False)
    try:
        result={k:run_file(k,v,output) for k,v in file_map.items()}
        report={'version':'sillage_historical_clean_v1','created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
                'run_dir':str(output),'status':'NORMALIZED_CANDIDATES_NOT_TRAINING_APPROVED',
                'google_trends_and_wikimedia_not_joined':True,'no_raw_exports_claim':True,
                'historical_signal_sources':result,
                'warnings':[
                    'Google Trends 0-100 series with different normalization_scope_id must not be compared directly.',
                    'Wikimedia project/language is not evidence of a consumer country; no country imputation.',
                    'These are pipeline snapshots, not independently verified original API HTTP payloads.',
                    'Wikimedia 12,690 documented observations not yet reconciled with legacy 11,776/15,212 versions.',
                    'Do not use 0 for missing or censored values; no missing values imputed.',
                    'Catalog V4 of 530 candidates not located; no IDs invented.',
                    'Rights and as-of availability remain to be reviewed prior to modeling.',
                    'Other product/food datasets not combined here.'
                ]}
        (output/'qa_summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
        (output/'README.md').write_text('# SILLAGE historical candidate tables\n\n'
          'Generated without touching existing files. Google Trends and Wikimedia were processed separately.\n'
          'Rows with invalid values, questionable flags or duplicated keys are held in separate review files, never discarded.\n'
          'NORMALIZED_CANDIDATE is a structural status, **not** legal clearance, training-readiness or evidence of clean geo inference.\n'
          'The source paths and SHA-256 hashes are recorded in qa_summary.json.\n',encoding='utf-8')
    except Exception:
        # Leave any partially written run intact for debugging; never remove or overwrite it.
        raise
    print('=== SILLAGE NORMALISATION HISTORIQUE ===')
    print('RUN:',output)
    for k,x in result.items():
        print(f'{k}: rows={x["rows"]} | topics={x["topic_ids_count"]} | candidates={x["statuses"].get("NORMALIZED_CANDIDATE",0)} | review={x["statuses"].get("NEEDS_REVIEW",0)} | quarantine={x["statuses"].get("QUARANTINED",0)} | duplicate_keys={x["duplicate_keys"]}')
    print('GT et Wikimedia separés; aucune suppression, aucun Git, aucun entrainement.')
    return 0

if __name__=='__main__':
    raise SystemExit(main())

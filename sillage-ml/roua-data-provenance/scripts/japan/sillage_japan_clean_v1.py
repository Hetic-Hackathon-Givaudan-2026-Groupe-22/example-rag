#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE Japan CAA+MEXT: lossless classification, separately by source.

Run from project root:
  py -3.12 SILLAGE_DATA_MASTER_V1/tools/sillage_japan_clean_v1.py

Inputs are copies under SILLAGE_DATA_MASTER_V1. No originals or previous outputs are edited.
Never equate regulator jurisdiction with country of sale, notifications with launches,
or food references with commercial product listings.
"""
import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, date, timezone
from pathlib import Path
import argparse
import sys

MASTER = Path(__file__).resolve().parents[1]
CAA_REL = Path('02_staging/japan/caa_20261130/import_run_20261130_99d3b693/normalized_candidates.csv')
CAA_RAW_REL = Path('01_raw/japan/caa_20261130/original_csv')
MEXT_REL = Path('02_staging/japan/mext_20261130/mext_food_composition_MASTER.csv')
MEXT_XLSX_REL = Path('01_raw/japan/mext_20261130/20260327-mxt_kagsei-mext-000029402_02.xlsx')
CAA_FIELDS = {'notification_id','notification_date','withdrawal_date','withdrawn_as_of_export',
              'product_name_ja','legal_food_category_ja','source_file','source_file_sha256',
              'export_snapshot_date','country_of_sales','actual_launch_date'}
MEXT_FIELDS = {'food_code','food_name_ja','food_group_code','food_group_name_ja'}
FOOD_CLASSES = {'加工食品(錠剤、カプセル剤等)':'TABLET_OR_CAPSULE',
                '加工食品(その他)':'OTHER_PROCESSED',
                '生鮮食品':'FRESH'}


def sha256(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(8*1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def read_csv(p, required):
    with p.open('r', encoding='utf-8-sig', newline='') as f:
        reader=csv.DictReader(f)
        fields=reader.fieldnames
        if not fields or not required.issubset(fields):
            raise RuntimeError(f'SCHEMA_INCOMPATIBLE {p}: missing {sorted(required-set(fields or []))}')
        rows=list(reader)
    return fields, rows


def iso_date(s):
    if not s: return None
    try: return date.fromisoformat(s)
    except (ValueError, TypeError): return False


def write_csv(p, fields, rows):
    with p.open('x',encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields, extrasaction='raise')
        w.writeheader()
        w.writerows(rows)


def main():
    parser=argparse.ArgumentParser(description='Nettoyage non destructif CAA/MEXT, sans fusion')
    parser.add_argument('--master',type=Path,default=MASTER)
    args=parser.parse_args()
    master=args.master.resolve()
    caa=master/CAA_REL
    rawdir=master/CAA_RAW_REL
    mext=master/MEXT_REL
    xlsx=master/MEXT_XLSX_REL
    for p in (caa, mext, xlsx):
        if not p.is_file():
            raise SystemExit(f'FICHIER INTROUVABLE : {p}')
    caa_fields,caa_rows=read_csv(caa, CAA_FIELDS)
    mext_fields,mext_rows=read_csv(mext, MEXT_FIELDS)

    # Independent SHA-256 verification of CAA parts referenced by normalized input.
    file_hash={}
    for r in caa_rows:
        name=r['source_file']
        if name and (name not in file_hash):
            if Path(name).name!=name:
                raise RuntimeError(f'UNSAFE_SOURCE_FILENAME: {name}')
            part=rawdir/name
            if not part.is_file():
                raise RuntimeError(f'MISSING_CAA_RAW_PART {part}')
            file_hash[name]=sha256(part)
        if not name or r['source_file_sha256'].lower()!=file_hash.get(name,'').lower():
            raise RuntimeError(f'CAA_SOURCE_HASH_MISMATCH row {r.get("notification_id")}, file {name}')
    if len(file_hash)!=10:
        raise RuntimeError(f'CAA_PARTS_EXPECTED_10_FOUND_{len(file_hash)}')

    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    input_sig=sha256(caa)[:8]+'_'+sha256(mext)[:8]
    out=master/'03_clean/japan'/f'run_{stamp}_{input_sig}'
    out.mkdir(parents=True,exist_ok=False)
    caa_seen=Counter(r['notification_id'] for r in caa_rows if r['notification_id'])
    mext_seen=Counter(r['food_code'] for r in mext_rows if r['food_code'])
    caa_all=[]; caa_review=[]; caa_capsule=[]; caa_food=[]
    caa_reasons=Counter(); form_counter=Counter(); withdrawn=0
    for r in caa_rows:
        reasons=[]
        nid=r['notification_id'].strip()
        if not nid: reasons.append('MISSING_NOTIFICATION_ID')
        if nid and caa_seen[nid]>1: reasons.append('DUPLICATE_NOTIFICATION_ID')
        if not r['product_name_ja'].strip(): reasons.append('MISSING_PRODUCT_NAME')
        filed=iso_date(r['notification_date'])
        withdrawn_date=iso_date(r['withdrawal_date'])
        snap=iso_date(r['export_snapshot_date'])
        if filed in (None,False): reasons.append('MISSING_OR_INVALID_NOTIFICATION_DATE')
        if withdrawn_date is False: reasons.append('INVALID_WITHDRAWAL_DATE')
        if snap in (None,False): reasons.append('MISSING_OR_INVALID_SNAPSHOT_DATE')
        if filed and snap and filed>snap: reasons.append('NOTIFICATION_AFTER_SNAPSHOT')
        if filed and withdrawn_date and withdrawn_date<filed:
            reasons.append('WITHDRAWAL_BEFORE_NOTIFICATION')
        observed_flag=r['withdrawn_as_of_export'].strip().lower()
        if observed_flag not in ('true','false') or (observed_flag=='true') != bool(withdrawn_date):
            reasons.append('WITHDRAWAL_FLAG_DATE_INCONSISTENT')
        if withdrawn_date: withdrawn+=1
        for col in ('planned_sale_start_date','revision_date'):
            if iso_date(r.get(col,'')) is False: reasons.append('INVALID_'+col.upper())
        product_form=FOOD_CLASSES.get(r['legal_food_category_ja'].strip(),'UNKNOWN_FORM')
        if product_form=='UNKNOWN_FORM': reasons.append('UNRECOGNIZED_LEGAL_CATEGORY')
        form_counter[product_form]+=1
        if r.get('country_of_sales','').strip():
            reasons.append('COUNTRY_OF_SALES_UNEXPECTED_FOR_THIS_STAGING')
        if r.get('actual_launch_date','').strip():
            reasons.append('ACTUAL_LAUNCH_UNEXPECTED_FOR_THIS_STAGING')
        state='REVIEW' if reasons else 'STRUCTURAL_CANDIDATE_RIGHTS_REVIEW'
        o=dict(r)
        o.update(sillage_record_id='JP_CAA:'+nid,product_form_class=product_form,
                 quality_status=state,quality_reasons='|'.join(reasons),
                 country_of_sales_evidenced='NO',actual_launch_evidenced='NO',
                 time_series_demand_evidenced='NO')
        caa_all.append(o)
        if reasons:
            caa_review.append(o)
            caa_reasons.update(reasons)
        if product_form=='TABLET_OR_CAPSULE': caa_capsule.append(o)
        elif product_form in ('OTHER_PROCESSED','FRESH'): caa_food.append(o)

    mext_all=[]; mext_review=[]; mext_reasons=Counter(); groups=Counter()
    nutrients=[f for f in mext_fields if f.startswith('src_')]
    for r in mext_rows:
        code=r['food_code'].strip()
        reasons=[]
        if not code: reasons.append('MISSING_FOOD_CODE')
        if code and mext_seen[code]>1: reasons.append('DUPLICATE_FOOD_CODE')
        if not r['food_name_ja'].strip(): reasons.append('MISSING_FOOD_NAME')
        if not r['food_group_code'].strip(): reasons.append('MISSING_FOOD_GROUP')
        if not r['food_group_name_ja'].strip(): reasons.append('MISSING_FOOD_GROUP_NAME')
        if code and len(code)!=5: reasons.append('NONSTANDARD_FOOD_CODE_LENGTH')
        groups[r['food_group_code']]+=1
        o=dict(r)
        o.update(sillage_food_ref_id='JP_MEXT:'+code,
                 quality_status='REVIEW' if reasons else 'STRUCTURAL_CANDIDATE_RIGHTS_REVIEW',
                 quality_reasons='|'.join(reasons),
                 source_id='JP_MEXT_FOOD_COMPOSITION',
                 source_url='https://www.mext.go.jp/content/20260327-mxt_kagsei-mext-000029402_02.xlsx',
                 source_jurisdiction='JP',country_of_sales='',
                 evidence_scope='FOOD_COMPOSITION_REFERENCE_NOT_MARKET_DEMAND',
                 nutrient_values_semantics='UNPARSED_SOURCE_STRINGS_KEEP_Tr_DASH_PARENTHESES')
        mext_all.append(o)
        if reasons:
            mext_review.append(o)
            mext_reasons.update(reasons)

    caa_cols=caa_fields+[c for c in caa_all[0] if c not in caa_fields]
    mext_cols=mext_fields+[c for c in mext_all[0] if c not in mext_fields]
    outputs={
      'caa_filings_all_candidates.csv':(caa_cols,caa_all),
      'caa_filings_review.csv':(caa_cols,caa_review),
      'caa_tablets_capsules_separate.csv':(caa_cols,caa_capsule),
      'caa_fresh_and_other_processed_candidates.csv':(caa_cols,caa_food),
      'mext_food_reference_all_candidates.csv':(mext_cols,mext_all),
      'mext_food_reference_review.csv':(mext_cols,mext_review),
    }
    for filename,(fields,rows) in outputs.items():
        write_csv(out/filename,fields,rows)

    report={
      'status':'CANDIDATES_STRUCTURALLY_CLASSIFIED_NOT_SEMANTIC_OR_RIGHTS_APPROVED',
      'created_utc':datetime.now(timezone.utc).isoformat(),
      'source_file_sha256':{str(CAA_REL):sha256(caa),str(MEXT_REL):sha256(mext),
                            str(MEXT_XLSX_REL):sha256(xlsx)},
      'caa_source_parts_verified_sha256':file_hash,
      'counts':{'caa_input':len(caa_rows),'caa_outputs':len(caa_all),
                'caa_unique_id':len(caa_seen),'caa_duplicate_ids':sum(v-1 for v in caa_seen.values()),
                'caa_withdrawal_dates':withdrawn,'caa_review':len(caa_review),
                'caa_form_breakdown':dict(form_counter), 'caa_review_reasons':dict(caa_reasons),
                'mext_input':len(mext_rows),'mext_outputs':len(mext_all),
                'mext_unique_food_codes':len(mext_seen),'mext_duplicate_codes':sum(v-1 for v in mext_seen.values()),
                'mext_nutrient_columns_preserved':len(nutrients),
                'mext_groups':dict(groups),'mext_review':len(mext_review),
                'mext_review_reasons':dict(mext_reasons)},
      'output_files_sha256':{name:sha256(out/name) for name in outputs},
      'source_coverage_notes':[
        'CAA declarations of functional foods are regulatory notifications, not product sales or product launch events.',
        'The CAA tablets/capsules group remains archived; it is not merged into culinary product signals.',
        'CAA withdrawal date is a regulatory field, not a market discontinuation date or proof of sales status.',
        'MEXT entries are generic food composition references, not retail products.',
        'MEXT nutrient tokens (Tr, -, parentheses) are preserved raw, without imputation or numeric coercion.',
        'Japanese authority location does not prove consumer sales in Japan; no country_of_sales inferred.',
        'CAA/MEXT are not merged with OFF and not treated as time-series popularity.',
        'Rights for processing/reuse and third party data require separate verification.',
        'Inputs remain intact; new versioned output; no Git; no model training.'
      ]
    }
    with (out/'qa_summary.json').open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    with (out/'README.md').open('x',encoding='utf-8') as f:
        f.write('# SILLAGE Japon - clean V1\n\n')
        f.write('CAA : déclarations réglementaires. MEXT : références de composition nutritionnelle.\n')
        f.write('Tableaux distincts, aucune inférence sur ventes/pays de commercialisation.\n')
        f.write('Consulter `qa_summary.json` pour les empreintes et les contrôles.\n')
        f.write('Aucune ligne rejetée; les sous-ensembles de revue sont des vues, pas des soustractions.\n')
    print('=== SILLAGE JAPAN CLEAN V1 ===')
    print('RUN:',out)
    print(f'CAA : records={len(caa_all)} | withdrawal_dates={withdrawn} | review={len(caa_review)} | capsules={len(caa_capsule)} | fresh_or_other_processed={len(caa_food)}')
    print(f'MEXT : records={len(mext_all)} | review={len(mext_review)} | distinct_food_codes={len(mext_seen)}')
    print('CAA originals verified:',len(file_hash),'files; XLSX MEXT present:',xlsx.is_file())
    print('Conservation CAA',len(caa_all),'/',len(caa_rows),'| MEXT',len(mext_all),'/',len(mext_rows))
    print('QA:',out/'qa_summary.json')
    print('AUCUN RAW MODIFIE — AUCUN GIT — AUCUN ENTRAINEMENT')

if __name__ == '__main__':
    main()

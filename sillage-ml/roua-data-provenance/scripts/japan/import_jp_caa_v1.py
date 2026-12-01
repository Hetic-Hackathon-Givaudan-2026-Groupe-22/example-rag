#!/usr/bin/env python3
"""Append-only official Japan CAA functional food declaration import (Python stdlib).

This is a NEW dataset, NOT a training time-series. No API calls and no changes to existing SILLAGE assets.
"""
from __future__ import annotations
import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import pathlib
import re
import sys
import uuid

SOURCE_ID = 'JP_CAA_FUNCTIONAL_FOOD_NOTIFICATIONS'
SOURCE_URL = 'https://www.fld.caa.go.jp/caaks/s/cssc01/'
SNAPSHOT = '2026-11-30'
EXPECTED_COLUMNS = 113
EXPECTED_SUFFIXES = set(range(1, 11))
REQUIRED = ['届出日','撤回日','変更日','届出番号','法人名','商品名','名称','機能性関与成分名',
            '食品の区分','販売開始予定日','（届出日から60日経過した場合）販売状況',
            '（１） 機能性関与成分を含む原材料名（届出食品が生鮮食品の場合は除く。）']
MAPPING = [
 ('notification_id','届出番号'),
 ('notification_date','届出日'),
 ('withdrawal_date','撤回日'),
 ('revision_date','変更日'),
 ('planned_sale_start_date','販売開始予定日'),
 ('product_name_ja','商品名'),
 ('food_description_ja','名称'),
 ('legal_food_category_ja','食品の区分'),
 ('company_name_ja','法人名'),
 ('functional_component_ja','機能性関与成分名'),
 ('functional_ingredient_source_ja','（１） 機能性関与成分を含む原材料名（届出食品が生鮮食品の場合は除く。）'),
 ('reported_sales_status_raw_ja','（届出日から60日経過した場合）販売状況'),
]
COLUMNS = ['source_id','source_url','export_snapshot_date','source_file','source_file_sha256'] + [x for x,_ in MAPPING] + [
 'withdrawn_as_of_export','source_jurisdiction','country_of_sales','actual_launch_date',
 'complete_ingredient_list','relevance_review_status','allowed_use_status','evidence_scope']

def digest(path: pathlib.Path) -> str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()

def parse_date(value: str, field: str, record_id: str) -> str:
 value=value.strip()
 if not value:return ''
 try:return dt.datetime.strptime(value,'%Y/%m/%d').date().isoformat()
 except ValueError: raise ValueError(f'Date invalide dans {field}, ID {record_id}: {value[:45]}')

def gather_files(folder: pathlib.Path):
 options=collections.defaultdict(list)
 for p in folder.iterdir():
  if p.is_file() and p.suffix.lower()=='.csv':
   m=re.search(r'_(\d+)(?:\(\d+\))?\.csv$',p.name)
   if m and 1<=int(m.group(1))<=10: options[int(m.group(1))].append(p)
 missing=EXPECTED_SUFFIXES-set(options)
 if missing:raise ValueError(f'Lots CSV manquants: {sorted(missing)} (besoin de _1 ... _10)')
 selected=[]; extras=[]
 for num in sorted(EXPECTED_SUFFIXES):
  candidates=sorted(options[num],key=lambda x: ('(' in x.name,x.name))
  checks={digest(p) for p in candidates}
  if len(checks)!=1:raise ValueError(f'Contenu différent pour le lot _{num}: vérifier avant de continuer')
  selected.append((num,candidates[0],next(iter(checks))))
  extras.extend([{'part':num,'ignored_identical_copy':x.name} for x in candidates[1:]])
 return selected,extras

def process(source: pathlib.Path,out: pathlib.Path):
 selected,duplicates=gather_files(source)
 if out.exists():raise FileExistsError(f'Refus d\'écraser un dossier existant : {out}')
 out.mkdir(parents=True)
 ids=set(); years=collections.Counter(); types=collections.Counter();missing=collections.Counter()
 details=[];rows=0;withdrawn=0;headers_reference=None
 with (out/'normalized_candidates.csv').open('w',encoding='utf-8-sig',newline='') as fout:
  wr=csv.DictWriter(fout,fieldnames=COLUMNS,extrasaction='ignore');wr.writeheader()
  for idx,path,sha in selected:
   count=0;date_min=None;date_max=None;local_withdrawn=0
   with path.open(encoding='utf-8-sig',newline='') as fin:
    reader=csv.DictReader(fin)
    if not reader.fieldnames or len(reader.fieldnames)!=EXPECTED_COLUMNS:
     raise ValueError(f'{path.name}: attendu {EXPECTED_COLUMNS} colonnes')
    # The official 113-column CAA export itself repeats an unrelated label ('相互作用の有無').
    # DictReader keeps the last of these; every field we SELECT must be unambiguous.
    selected_column_names=[v for _,v in MAPPING]
    if any(reader.fieldnames.count(col)!=1 for col in selected_column_names):
     raise ValueError(f'{path.name}: colonne choisie absente ou ambiguë')
    for col in REQUIRED:
     if col not in reader.fieldnames:raise ValueError(f'{path.name}: colonne obligatoire absente: {col}')
    if headers_reference is None:headers_reference=reader.fieldnames
    elif headers_reference!=reader.fieldnames:raise ValueError('Les dix lots ont des colonnes différentes')
    for record in reader:
     identifier=record['届出番号'].strip()
     if not identifier or identifier in ids:raise ValueError(f'ID manquant ou répété: {identifier}')
     ids.add(identifier)
     data={col:record[src].strip() for col,src in MAPPING}
     for field in ['notification_date','withdrawal_date','revision_date','planned_sale_start_date']:
      data[field]=parse_date(data[field],field,identifier)
     if not data['notification_date'] or not data['product_name_ja']:
      raise ValueError(f'Date ou nom de produit obligatoire manquant: {identifier}')
     yr=data['notification_date'][:4]; years[yr]+=1
     types[data['legal_food_category_ja']]+=1
     for fld in ['planned_sale_start_date','functional_ingredient_source_ja','reported_sales_status_raw_ja']:
      missing[fld]+=int(not bool(data[fld]))
     is_withdrawn=bool(data['withdrawal_date']);withdrawn+=is_withdrawn;local_withdrawn+=is_withdrawn
     full={'source_id':SOURCE_ID,'source_url':SOURCE_URL,'export_snapshot_date':SNAPSHOT,
        'source_file':path.name,'source_file_sha256':sha,**data,
        'withdrawn_as_of_export':'true' if is_withdrawn else 'false',
        'source_jurisdiction':'JP','country_of_sales':'','actual_launch_date':'',
        'complete_ingredient_list':'','relevance_review_status':'NOT_REVIEWED',
        'allowed_use_status':'REVIEW_DATASET_TERMS_AND_THIRD_PARTY_RIGHTS',
        'evidence_scope':'REGULATORY_NOTIFICATION_NOT_SALES_OR_CONSUMER_DEMAND'}
     wr.writerow(full)
     count+=1;rows+=1
     date_min=min(date_min,data['notification_date']) if date_min else data['notification_date']
     date_max=max(date_max,data['notification_date']) if date_max else data['notification_date']
   details.append({'part':idx,'filename':path.name,'size_bytes':path.stat().st_size,
                   'sha256':sha,'rows':count,'notification_date_min':date_min,
                   'notification_date_max':date_max,'withdrawn_rows':local_withdrawn})
 def dump(name,obj):
  (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 with (out/'file_manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
  cw=csv.DictWriter(f,fieldnames=list(details[0]));cw.writeheader();cw.writerows(details)
 with (out/'year_coverage.csv').open('w',encoding='utf-8-sig',newline='') as f:
  cw=csv.writer(f);cw.writerow(['notification_year','declarations_count'])
  for y in sorted(years):cw.writerow([y,years[y]])
 with (out/'selected_fields_dictionary.csv').open('w',encoding='utf-8-sig',newline='') as f:
  cw=csv.writer(f);cw.writerow(['normalized_field','original_japanese_field','interpretation'])
  for normalized,japanese in MAPPING:
   meaning={
    'notification_date':'Regulatory filing/notification date, not product launch',
    'planned_sale_start_date':'Planned sale date in filing, not verified launch',
    'withdrawal_date':'Withdrawal notification date, not sales stop evidence',
    'reported_sales_status_raw_ja':'Self-reported status in source; DO NOT interpret as audited sales',
    'functional_ingredient_source_ja':'Ingredient source containing functional component, NOT complete ingredients'
   }.get(normalized,'Raw regulatory metadata, original Japanese text retained')
   cw.writerow([normalized,japanese,meaning])
  cw.writerow(['withdrawn_as_of_export','derived from 撤回日','True when withdrawal date is populated; not verified absence from sale'])
  cw.writerow(['source_jurisdiction','constant JP','Issuer geography, NOT sales market'])
 qa={'status':'IMPORTED_NEEDS_SEMANTIC_AND_RIGHTS_REVIEW','source_id':SOURCE_ID,
     'snapshot_date':SNAPSHOT,'files_input_distinct':len(selected),'ignored_identical_copies':duplicates,
     'rows_imported':rows,'unique_notification_ids':len(ids), 'duplicate_notification_ids':0,
     'withdrawn_with_date':withdrawn,'without_withdrawal_date':rows-withdrawn,
     'missing_selected_fields':dict(missing),'food_type_breakdown':dict(types),
     'years':dict(sorted(years.items())),'source_scope':'Functional-claim food notifications ONLY',
     'not_valid_for':['sales volumes','search demand','actual launch','country-specific consumer adoption','direct M3 forecasting'],
     'notes':['No missing sales market is imputed','No mention of withdrawn means only no withdrawal recorded in snapshot',
              'No actual sale/launch is inferred from planned dates','Functional source ingredient is not complete product ingredient list',
              'No country of sales is asserted from Japanese regulator location']}
 dump('qa_summary.json',qa)
 dump('manifest.json',{'source_id':SOURCE_ID,'source_url':SOURCE_URL,'terms_url':'https://www.caa.go.jp/terms_of_use/',
    'snapshot_date':SNAPSHOT,'processing_software':'tools/import_jp_caa_v1.py',
    'processing':'UTF-8 BOM CSV, column-exact, date ISO conversion, avoid fields containing personal contact data',
    'selected_inputs':details,'ignored_identical_copies':duplicates,
    'row_count':rows,'unique_notification_ids':len(ids),
    'permission_note':'Website general terms indicate reuse with attribution and edited-content notice; dataset-specific and third-party restrictions require review',
    'data_use_status':'DESCRIPTIVE_CANDIDATES_NOT_APPROVED_AS_TRAINING_SIGNAL'})
 print(json.dumps({'status':qa['status'],'run_dir':str(out),'rows':rows,'withdrawn':withdrawn,
                   'file_count':len(selected),'duplicate_ids':0},ensure_ascii=False,indent=2))
 return qa

def main():
 p=argparse.ArgumentParser(description='SILLAGE Japon CAA — import additif des 10 CSV officiels')
 p.add_argument('--input-dir',required=True,help='Dossier avec CSV originaux _1.._10')
 p.add_argument('--out-base',default='output/japan_caa')
 a=p.parse_args()
 base=pathlib.Path(a.out_base)
 dest=base/('run_'+SNAPSHOT.replace('-','')+'_'+uuid.uuid4().hex[:8])
 try:process(pathlib.Path(a.input_dir),dest)
 except Exception as e:
  print('ERROR:',e,file=sys.stderr);return 2
 return 0
if __name__=='__main__':sys.exit(main())

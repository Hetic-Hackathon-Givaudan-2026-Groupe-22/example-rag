#!/usr/bin/env python3
"""SILLAGE DATA MASTER V1: non-destructive local SQLite assembly.

Inputs: existing cleaned versions only. No API, no training, no Git and no overwrite.
Everything imported as text to preserve source semantics, units and leading zeroes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

csv.field_size_limit(10_000_000)

CONFIG = {
    'history': ('03_clean/historical_signals', 'review_v2_*', [
        'google_trends_structural_candidates.csv',
        'google_trends_censored_lt1_review.csv',
        'wikimedia_language_only_candidates.csv',
        'wikimedia_mapping_review.csv',
        'wikimedia_out_of_scope.csv',
        'qa_review_v2.json',
    ]),
    'off': ('03_clean/products/off_pilot20', 'run_*', [
        'off_products_unique_candidates.csv',
        'off_concept_product_links_candidates.csv',
        'off_pilot_concepts_observed.csv',
        'qa_summary.json',
    ]),
    'japan': ('03_clean/japan', 'run_*', [
        'caa_filings_all_candidates.csv',
        'mext_food_reference_all_candidates.csv',
        'qa_summary.json',
    ]),
}

SOURCES = [
    ('google_trends_structural_candidates.csv', 'google_trends', 'STRUCTURAL_CANDIDATE'),
    ('google_trends_censored_lt1_review.csv', 'google_trends', 'CENSORED_LT_1_REVIEW'),
    ('wikimedia_language_only_candidates.csv', 'wikimedia', 'LANGUAGE_ONLY_CANDIDATE'),
    ('wikimedia_mapping_review.csv', 'wikimedia', 'CONCEPT_MAPPING_REVIEW'),
    ('wikimedia_out_of_scope.csv', 'wikimedia', 'OUT_OF_FOOD_SCOPE'),
    ('off_products_unique_candidates.csv', 'off_products', 'DESCRIPTIVE_CANDIDATE'),
    ('off_concept_product_links_candidates.csv', 'off_concept_links', 'CANDIDATE_MATCH'),
    ('off_pilot_concepts_observed.csv', 'off_concepts', 'UNMAPPED_V4'),
    ('caa_filings_all_candidates.csv', 'japan_caa', 'REGULATORY_DECLARATION'),
    ('mext_food_reference_all_candidates.csv', 'japan_mext', 'FOOD_COMPOSITION_REFERENCE'),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def load_json(path: Path) -> dict:
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def locate(master: Path, group: str, explicit: str | None) -> Path:
    rel, pattern, required = CONFIG[group]
    if explicit:
        folder = Path(explicit).resolve()
    else:
        matches = sorted((master / rel).glob(pattern), reverse=True)
        valid = [d for d in matches if d.is_dir() and all((d / f).is_file() for f in required)]
        if not valid:
            raise RuntimeError(f'NO_COMPLETE_{group.upper()}_RUN_FOUND under {master / rel}')
        folder = valid[0]
    if not folder.is_dir():
        raise RuntimeError(f'MISSING_RUN_DIR {folder}')
    missing = [name for name in required if not (folder / name).is_file()]
    if missing:
        raise RuntimeError(f'INCOMPLETE_{group.upper()}_RUN {folder}: {missing}')
    if master not in folder.parents:
        raise RuntimeError(f'RUN_OUTSIDE_MASTER {folder}')
    return folder


def sql_identifier(s: str) -> str:
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', s):
        raise ValueError(f'Unsafe SQL identifier: {s!r}')
    return '"' + s + '"'


def slug(s: str) -> str:
    s = unicodedata.normalize('NFKD', s.strip().lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'_+', '_', re.sub(r'[^a-z0-9]+', '_', s)).strip('_')


def scan_csv_header(path: Path) -> list[str]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        fields = csv.DictReader(f).fieldnames
    if not fields or len(set(fields)) != len(fields):
        raise RuntimeError(f'INVALID_HEADERS {path}')
    for col in fields:
        sql_identifier(col)
    return fields


def import_rows(db: sqlite3.Connection, table: str, items: list[tuple[Path,str]], stored: list[dict]) -> int:
    """Use one table for each family; each row retains own partition and origin path."""
    seen_fields = []
    for path, _ in items:
        for field in scan_csv_header(path):
            if field not in seen_fields:
                seen_fields.append(field)
    assert 'partition_status' not in seen_fields and 'input_file' not in seen_fields
    tableq = sql_identifier(table)
    headers = seen_fields + ['partition_status','input_file']
    db.execute(f'CREATE TABLE {tableq} (source_row_number INTEGER PRIMARY KEY, ' + ', '.join(sql_identifier(k) + ' TEXT' for k in headers) + ')')
    ins = f'INSERT INTO {tableq} (' + ','.join(sql_identifier(k) for k in headers) + ') VALUES (' + ','.join('?' for _ in headers) + ')'
    batch = []
    total = 0
    for path, part in items:
        count = 0
        with path.open('r', encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                batch.append(tuple(row.get(k,'') or '' for k in seen_fields) + (part, str(path)))
                count += 1
                total += 1
                if len(batch) >= 1000:
                    db.executemany(ins, batch)
                    batch.clear()
        if batch:
            db.executemany(ins, batch)
            batch.clear()
        stored.append({'table':table, 'file':str(path), 'sha256':sha256(path), 'rows':count, 'partition':part})
    return total


def build_registry(db: sqlite3.Connection) -> dict:
    # Identical legacy GT/Wikimedia topic_id may refer to same topic label,
    # but the Wikipedia article/page mappings remain independently reviewable.
    gt = {r[0] for r in db.execute("SELECT DISTINCT topic_id FROM google_trends WHERE topic_id != ''")}
    wk = {r[0] for r in db.execute("SELECT DISTINCT topic_id FROM wikimedia WHERE topic_id != ''")}
    off_rows = list(db.execute('SELECT provisional_concept_id,concept_label,candidate_links FROM off_concepts'))
    universe = gt | wk
    registry_rows = []
    for term in sorted(universe):
        state = 'REVIEW_OUT_OF_SCOPE' if term == 'oud' else 'EXISTING_LEGACY_TOPIC_NOT_V4_APPROVED'
        registry_rows.append(('LEGACY:'+term, term, 'legacy_topic', int(term in gt), int(term in wk), '', '', state))
    suggestions = []
    for tid, label, count in sorted(off_rows):
        registry_rows.append(('OFF:'+tid, label, 'off_provisional', 0, 0, tid, '', 'UNMAPPED_TO_APPROVED_V4'))
        candidate = 'LEGACY:'+slug(tid.removeprefix('TMP_')) if slug(tid.removeprefix('TMP_')) in universe else ''
        suggestions.append((tid, label, candidate, count, 'UNREVIEWED', 'EXACT_SLUG_SUGGESTION_ONLY' if candidate else 'NO_EXACT_SLUG_MATCH'))
    db.execute('''CREATE TABLE concept_registry (
        registry_key TEXT PRIMARY KEY, label TEXT, registry_type TEXT,
        observed_in_google_trends INTEGER, observed_in_wikimedia INTEGER,
        off_provisional_id TEXT, approved_v4_id TEXT, review_status TEXT)''')
    db.executemany('INSERT INTO concept_registry VALUES (?,?,?,?,?,?,?,?)',registry_rows)
    db.execute('''CREATE TABLE concept_crosswalk_review (
        off_provisional_id TEXT PRIMARY KEY, concept_label TEXT,
        legacy_match_suggestion TEXT, off_candidate_links TEXT,
        approval_status TEXT, match_method TEXT)''')
    db.executemany('INSERT INTO concept_crosswalk_review VALUES (?,?,?,?,?,?)', suggestions)
    return {
        'legacy_topics_all':len(universe), 'legacy_gt_topics':len(gt),
        'legacy_wikimedia_topics':len(wk), 'legacy_food_scope_topic_ids':len(universe-{'oud'}),
        'off_provisional_ids':len(off_rows),
        'unreviewed_off_exact_slug_suggestions':sum(bool(r[2]) for r in suggestions),
        'distinct_registry_keys_not_approved_concepts':len(registry_rows),
        'approved_v4_ids':0,
    }


def csv_export(db: sqlite3.Connection, query: str, cols: list[str], path: Path):
    with path.open('x', newline='', encoding='utf-8-sig') as f:
        w=csv.writer(f)
        w.writerow(cols)
        for row in db.execute(query):
            w.writerow(row)


def main():
    ap=argparse.ArgumentParser(description='Build versioned SQLite SILLAGE master (no training, no Git)')
    ap.add_argument('--master', type=Path, default=Path(__file__).resolve().parents[1])
    ap.add_argument('--historical-run', help='Optional explicit path; default latest complete V2 run')
    ap.add_argument('--off-run', help='Optional explicit path; default latest complete OFF clean run')
    ap.add_argument('--japan-run', help='Optional explicit path; default latest complete JP clean run')
    args=ap.parse_args()
    master=args.master.resolve()
    if not (master / '01_raw').is_dir():
        raise SystemExit(f'Wrong master directory: {master}')
    dirs={grp:locate(master,grp,getattr(args, grp+'_'+'run') if grp != 'history' else args.historical_run)
          for grp in CONFIG}
    jqa=load_json(dirs['japan'] / 'qa_summary.json')
    oqa=load_json(dirs['off'] / 'qa_summary.json')
    hqa=load_json(dirs['history'] / 'qa_review_v2.json')
    if not hqa.get('conservation_check',{}).get('passed'):
        raise RuntimeError('HISTORICAL_CONSERVATION_NOT_PASSED')
    if jqa.get('counts',{}).get('caa_input') != jqa.get('counts',{}).get('caa_outputs') or jqa.get('counts',{}).get('mext_input') != jqa.get('counts',{}).get('mext_outputs'):
        raise RuntimeError('JAPAN_CONSERVATION_NOT_PASSED')
    totalfiles = {}
    for group,folder in dirs.items():
        for filename in CONFIG[group][2]:
            if filename.endswith('.csv'):
                totalfiles[filename]=(folder/filename,group)
    for filename,(path,group) in totalfiles.items():
        expected = jqa.get('output_files_sha256',{}).get(filename) if group=='japan' else oqa.get('output_sha256',{}).get(filename) if group=='off' else None
        if expected and sha256(path)!=expected:
            raise RuntimeError(f'INTEGRITY_MISMATCH_{group.upper()} {path}')
    dt=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=master/'04_master'/f'build_{dt}_{uuid.uuid4().hex[:8]}'
    out.mkdir(parents=True,exist_ok=False)
    (out/'.INCOMPLETE').write_text('Building in progress; ignore until .COMPLETED exists.\n',encoding='utf-8')
    dbfile=out/'sillage_data_master.sqlite'
    source_manifest=[]
    c=sqlite3.connect(dbfile)
    c.execute('PRAGMA synchronous = FULL')
    c.execute('PRAGMA journal_mode = DELETE')
    imported={}
    try:
        for table, filenames in [
            ('google_trends',SOURCES[0:2]),('wikimedia',SOURCES[2:5]),
            ('off_products',SOURCES[5:6]),('off_concept_links',SOURCES[6:7]),
            ('off_concepts',SOURCES[7:8]),('japan_caa',SOURCES[8:9]),
            ('japan_mext',SOURCES[9:10])]:
            imported[table]=import_rows(c,table,[(totalfiles[f][0], status) for f,_,status in filenames],source_manifest)
            print('IMPORTED',table,imported[table],flush=True)
        expected={
            'google_trends':hqa['rows_per_output']['gt_structural']+hqa['rows_per_output']['gt_censored'],
            'wikimedia':hqa['rows_per_output']['wiki_language']+hqa['rows_per_output']['wiki_mapping']+hqa['rows_per_output']['wiki_out_scope'],
            'off_products':oqa['output_counts']['unique_barcodes'],
            'off_concept_links':oqa['output_counts']['product_concept_link_candidates'],
            'off_concepts':oqa['output_counts']['provisional_concepts'],
            'japan_caa':jqa['counts']['caa_input'],
            'japan_mext':jqa['counts']['mext_input'],
        }
        for tab, val in expected.items():
            if imported[tab]!=val:
                raise RuntimeError(f'ROW_COUNT_MISMATCH {tab} {imported[tab]} != {val}')
        concepts=build_registry(c)
        checks={
            'off_product_barcode_unique':c.execute('SELECT COUNT(DISTINCT barcode) FROM off_products').fetchone()[0],
            'off_links_with_missing_product':c.execute('SELECT COUNT(*) FROM off_concept_links l LEFT JOIN off_products p ON l.barcode=p.barcode WHERE p.barcode IS NULL').fetchone()[0],
            'caa_notification_ids_unique':c.execute('SELECT COUNT(DISTINCT notification_id) FROM japan_caa').fetchone()[0],
            'mext_food_codes_unique':c.execute('SELECT COUNT(DISTINCT food_code) FROM japan_mext').fetchone()[0],
            'gt_censored_partition_rows':c.execute("SELECT COUNT(*) FROM google_trends WHERE partition_status='CENSORED_LT_1_REVIEW'").fetchone()[0],
            'wiki_mapping_review_rows':c.execute("SELECT COUNT(*) FROM wikimedia WHERE partition_status='CONCEPT_MAPPING_REVIEW'").fetchone()[0],
            'wiki_out_of_scope_rows':c.execute("SELECT COUNT(*) FROM wikimedia WHERE partition_status='OUT_OF_FOOD_SCOPE'").fetchone()[0],
        }
        assert checks['off_product_barcode_unique']==imported['off_products']
        assert checks['off_links_with_missing_product']==0
        assert checks['caa_notification_ids_unique']==imported['japan_caa']
        assert checks['mext_food_codes_unique']==imported['japan_mext']
        c.execute('CREATE INDEX idx_gt_concept_market_month ON google_trends(topic_id,country_iso2,period_start)')
        c.execute('CREATE INDEX idx_wiki_concept_project_month ON wikimedia(topic_id,wiki_project,period_start)')
        c.execute('CREATE INDEX idx_off_products_barcode ON off_products(barcode)')
        c.execute('CREATE INDEX idx_off_links_barcode ON off_concept_links(barcode)')
        c.execute('CREATE INDEX idx_off_links_concept ON off_concept_links(concept_id)')
        c.execute('CREATE INDEX idx_caa_notice ON japan_caa(notification_id)')
        c.execute('CREATE INDEX idx_mext_code ON japan_mext(food_code)')
        c.execute('CREATE TABLE source_manifest (table_name TEXT, file_path TEXT, sha256 TEXT, rows INTEGER, partition TEXT)')
        c.executemany('INSERT INTO source_manifest VALUES (?,?,?,?,?)',[(z['table'],z['file'],z['sha256'],z['rows'],z['partition']) for z in source_manifest])
        c.commit()
        integrity=c.execute('PRAGMA integrity_check').fetchone()[0]
        if integrity != 'ok':
            raise RuntimeError(f'SQLITE_INTEGRITY_CHECK {integrity}')
        csv_export(c,'SELECT * FROM concept_registry', ['registry_key','label','registry_type','observed_in_google_trends','observed_in_wikimedia','off_provisional_id','approved_v4_id','review_status'],out/'concept_registry.csv')
        csv_export(c,'SELECT * FROM concept_crosswalk_review', ['off_provisional_id','concept_label','legacy_match_suggestion','off_candidate_links','approval_status','match_method'],out/'concept_crosswalk_review.csv')
    finally:
        c.close()
    summary={
        'status':'MASTER_ASSEMBLED_NOT_TRAINING_APPROVED',
        'timestamp_utc':datetime.now(timezone.utc).isoformat(),
        'master_root':str(master), 'run_paths':{k:str(v) for k,v in dirs.items()},
        'db_file':'sillage_data_master.sqlite', 'db_sha256':sha256(dbfile),
        'source_manifest':source_manifest, 'table_counts':imported,
        'concept_registry':concepts, 'integrity_checks':checks,
        'semantic_restrictions':[
            'No trained model; no Git; no source data overwritten.',
            'Google Trends 0–100 normalization scopes must not be compared without matching normalization_scope_id.',
            'GT <1 values remain censored; proxy 0.5 is not exact.',
            'Wikimedia pageview counts are language/project scoped; no consumer market attribution.',
            'Wikimedia mapping_review and out_of_scope are kept, not approved.',
            'OFF concept-product links are text-based candidates, not ground truth.',
            'CAA notices are regulatory declarations, not evidence of sales or market launches.',
            'MEXT nutrition is generic reference data, not retail sales or trends.',
            'No 530-concept V4 catalog located; all OFF provisional mappings require human approval.',
            'Rights, historic as-of metadata and 12,690 Wikimedia legacy count remain unresolved.',
        ]
    }
    with (out/'master_qa.json').open('x',encoding='utf-8') as f:
        json.dump(summary,f,indent=2,ensure_ascii=False)
    with (out/'README.md').open('x',encoding='utf-8') as f:
        f.write('''# SILLAGE DATA MASTER V1 — local build

Status: **structural assembly only, NOT training approved**.\n
- `sillage_data_master.sqlite` — one relational database, separate typed-by-source tables with original text fields and partition statuses.\n- `concept_registry.csv` — inventory of existing GT/Wikipedia topic IDs and provisional OFF IDs; no approved V4 IDs.\n- `concept_crosswalk_review.csv` — suggestions ONLY, human approval mandatory.\n- `master_qa.json` — SHA-256, row counts, integrity checks, source locations.\n
Tables: `google_trends`, `wikimedia`, `off_products`, `off_concept_links`, `off_concepts`, `japan_caa`, `japan_mext`, `concept_registry`, `concept_crosswalk_review`, `source_manifest`.\n
**Not merged into one misleading training CSV**. Never sum source row counts as independent concept/market observations. Source RAW and clean versions remain unchanged.\n
Outstanding: reconcile 12,690 Wikimedia legacy reference, review rights, reconcile/validate 530 V4 candidate concepts, expand temporal concept coverage, audit market and period coverage.\n''')
    (out/'.INCOMPLETE').unlink()
    (out/'.COMPLETED').write_text('Integrity checks passed. Not training approved.\n',encoding='utf-8')
    print('\n=== SILLAGE DATA MASTER — ASSEMBLY V1 ===')
    print('RUN:',out)
    print('SQLite integrity: OK | OFF orphan links:',checks['off_links_with_missing_product'])
    print('CONCEPTS LEGACY:', concepts['legacy_topics_all'],'| OFF PROVISIONAL:', concepts['off_provisional_ids'],'| V4 APPROVED: 0')
    print('QA:',out/'master_qa.json')
    print('ORIGINAUX INTACTS — AUCUN GIT — AUCUN ENTRAINEMENT')

if __name__=='__main__':
    main()

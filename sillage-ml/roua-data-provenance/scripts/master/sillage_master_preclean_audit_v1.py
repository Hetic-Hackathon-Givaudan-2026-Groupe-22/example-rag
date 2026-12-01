#!/usr/bin/env python3
"""SILLAGE DATA MASTER V1 — read-only semantic pre-cleaning audit.

No source/archived file is modified. New reports are placed in 05_audits.
No Git, no training, no attempt to convert declarations into trend signals.
Python 3.12 standard library only.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

MASTER = Path(__file__).resolve().parents[1]
NULL = {'', 'nan', 'none', 'null', 'na', 'n/a'}
DATE = re.compile(r'^\d{4}-\d{2}(?:-\d{2})?$')


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8*1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def csv_iter(path: Path):
    # All expected processed/staging sources are CSV UTF-8; originals are not parsed.
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f'En-tete manquant: {path}')
        yield reader.fieldnames
        for row in reader:
            if None in row:  # row has more fields than header; flag loudly
                raise ValueError(f'Ligne avec trop de colonnes: {path}')
            yield row


def inspect_csv(path: Path, special: str = '') -> dict:
    it = csv_iter(path)
    cols = next(it)
    record_count = 0
    missing = Counter()
    uniques = defaultdict(set)
    min_month = None
    max_month = None
    markets = Counter()
    dups = Counter()
    malformed = Counter()
    row_examples = []
    uniqueness_keys = {
        'google_trends': ['topic_id', 'country_iso2', 'period_start'],
        'off': ['candidate_id'],
        'japan_mext': ['food_code'],
        'japan_caa': [],
    }.get(special, [])
    tracked_cols = {
        'google_trends': ['topic_id','country_iso2','period_start','value','normalization_scope_id','is_synthetic','raw_file'],
        'off': ['concept_id','barcode','candidate_id','markets_declared','match_review_status','categories_tags'],
        'japan_mext': ['food_code','food_name_ja'],
    }.get(special, [])
    for row in it:
        record_count += 1
        for col in tracked_cols:
            if col in row and str(row[col]).strip().lower() in NULL:
                missing[col] += 1
        if special == 'google_trends':
            t = row.get('topic_id','').strip()
            m = row.get('country_iso2','').strip()
            p = row.get('period_start','').strip()
            uniques['concepts'].add(t)
            uniques['country_codes'].add(m)
            uniques['series'].add(f'{t}|{m}')
            markets[m] += 1
            if not DATE.match(p):
                malformed['dates'] += 1
            else:
                mon = p[:7]
                min_month = mon if min_month is None else min(min_month, mon)
                max_month = mon if max_month is None else max(max_month, mon)
            if str(row.get('is_synthetic','')).strip().lower() in {'true','1','yes'}:
                malformed['synthetic_rows'] += 1
            if row.get('raw_file','').strip():
                uniques['raw_file_references'].add(row['raw_file'].strip())
            key = (t,m,p)
        elif special == 'off':
            uniques['concepts'].add(row.get('concept_id',''))
            code = row.get('barcode','').strip()
            if code:
                uniques['barcodes'].add(code)
            mk = row.get('markets_declared','').strip()
            if mk:
                for value in re.split(r'[;,|]', mk):
                    if value.strip(): markets[value.strip()] += 1
            if re.search(r'(?:^|,)en:(?:null|undefined)(?:$|,)',row.get('categories_tags',''),flags=re.I):
                malformed['invalid_category_tokens'] += 1
            if 'ingredients_tags' not in row and not row.get('ingredients_text'):
                malformed['no_ingredients'] += 1
            key = (row.get('candidate_id',''),)
        elif special == 'japan_mext':
            uniques['food_codes'].add(row.get('food_code',''))
            key = (row.get('food_code',''),)
        else:
            key = None
        if key and all(key):
            dups[key] += 1
        if special == 'other' and record_count <= 2:
            row_examples.append(', '.join(f'{k}={str(v)[:35]}' for k,v in list(row.items())[:4]))
    result = {'file':str(path.relative_to(MASTER)), 'rows':record_count, 'column_count':len(cols),
              'columns':cols, 'missing_selected':dict(missing), 'anomalies':dict(malformed)}
    if special == 'google_trends':
        result.update({'distinct_concepts':len(uniques['concepts'] - {''}),
                       'distinct_series':len(uniques['series']),
                       'markets':dict(markets), 'min_month':min_month,'max_month':max_month,
                       'raw_file_references':len(uniques['raw_file_references']),
                       'duplicate_concept_market_month':sum(v-1 for v in dups.values() if v > 1)})
    elif special == 'off':
        result.update({'distinct_pilot_concepts':len(uniques['concepts'] - {''}),
                       'distinct_barcodes':len(uniques['barcodes']),
                       'markets_as_declared_in_candidates':dict(markets),
                       'duplicate_candidate_ids':sum(v-1 for v in dups.values() if v > 1)})
    elif special == 'japan_mext':
        result.update({'distinct_food_codes':len(uniques['food_codes'] - {''}),
                       'duplicate_food_codes':sum(v-1 for v in dups.values() if v > 1)})
    if special == 'other': result['samples'] = row_examples
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description='Audit structure & provenance, sans modifier la base')
    ap.add_argument('--master', type=Path, default=MASTER,
                    help='SILLAGE_DATA_MASTER_V1 (default: derived from script path)')
    ap.add_argument('--skip-hash', action='store_true',
                    help='Diagnostic rapide sans controle de hash; ne suffit pas pour certifier integrite')
    a = ap.parse_args()
    root = a.master.resolve()
    if root != MASTER.resolve():
        print('ERREUR: le script doit etre dans le dossier SILLAGE_DATA_MASTER_V1/tools et auditer sa propre base.',file=sys.stderr)
        return 2
    manifest_dir = root / '07_manifests'
    manifests = sorted(manifest_dir.glob('copy_manifest_*.csv'))
    if not manifests:
        print('ERREUR: aucun manifeste de copie trouve dans 07_manifests/', file=sys.stderr)
        return 2
    manifest = manifests[-1]
    records = []
    with manifest.open(encoding='utf-8-sig',newline='') as f:
        records = list(csv.DictReader(f))
    counts = Counter()
    failures = []
    by_group = Counter()
    for rec in records:
        status = rec.get('status','')
        counts[status] += 1
        dst = Path(rec.get('destination',''))
        if status not in {'COPIED_VERIFIED','ALREADY_PRESENT_VERIFIED'}:
            failures.append(f'Statut non valide: {status} ({dst.name})')
            continue
        by_group[rec.get('group','?')] += 1
        if not dst.is_file():
            failures.append(f'Copie manquante: {dst.name}')
            continue
        if not a.skip_hash:
            expected = rec.get('destination_sha256','').strip().lower()
            actual = sha256(dst)
            if not expected or actual != expected:
                failures.append(f'Empreinte differente/absente: {dst.name}')
    summaries = {}
    checks = {
        'google_trends': ('02_staging/google_trends/legacy_m3/m3_30_foods_geo_2019_2026.csv','google_trends'),
        'wikipedia_lot': ('02_staging/wikimedia/legacy_archives/20261112_lot01/signals.csv','other'),
        'off_pilot': ('02_staging/open_food_facts/pilot20/off_product_candidates.csv','off'),
        'japan_mext': ('02_staging/japan/mext_20261130/mext_food_composition_MASTER.csv','japan_mext'),
        'pilot_concepts': ('00_registry/candidates/pilot20_candidates_local_markets.csv','other'),
        'v4_mapping_queue': ('00_registry/candidates/concept_v4_mapping_to_review.csv','other'),
    }
    for name, (relative, kind) in checks.items():
        p = root / relative
        if p.is_file():
            try: summaries[name] = inspect_csv(p,kind)
            except Exception as exc: summaries[name] = {'error':f'{type(exc).__name__}: {exc}', 'file':relative}
        else: summaries[name] = {'error':'FICHIER ABSENT','file':relative}
    jp_caa = root/'02_staging/japan/caa_20261130/import_run_20261130_99d3b693'
    summaries['japan_caa_staging_files'] = [str(p.relative_to(root)) for p in sorted(jp_caa.rglob('*')) if p.is_file()][:100] if jp_caa.is_dir() else []
    raw_gt = [p for p in (root/'01_raw/google_trends').rglob('*') if p.is_file()]
    raw_wp = [p for p in (root/'01_raw/wikimedia').rglob('*') if p.is_file()]
    warnings = [
        'Archives planifiees != corpus total; verifier autres exports locaux et 12 690 observations Wikimedia documentees.',
        'Ne pas additionner les 450 lignes Wikipedia lot01 aux 12 690 sans reconciliation.',
        'Les produits OFF, declarations CAA et references MEXT ne sont pas des observations de tendance.',
        '30 concepts suivis historiquement != 530 candidats V4; catalogue V4 original non retrouve.',
        'Le statut droits des sources JP CAA/MEXT et OFF doit etre valide avant diffusion/entrainement.',
        'Aucune donnee source brute ne doit etre remplacee ni normalisee en place.'
    ]
    if not raw_gt: warnings.insert(0,'Google Trends: aucun export dans 01_raw/google_trends (seul fichier traite M3 archive).')
    if not raw_wp: warnings.insert(0,'Wikimedia: aucun export dans 01_raw/wikimedia (lot signaux historique uniquement).')
    payload={'audit_version':'preclean_v1','timestamp_utc':datetime.now(timezone.utc).isoformat(),
             'manifest':str(manifest.relative_to(root)), 'entries':len(records),'copy_status_counts':dict(counts),
             'copy_groups':dict(by_group), 'sha256_checked':not a.skip_hash,
             'integrity_failures':failures, 'source_summaries':summaries,
             'raw_exports_present':{'google_trends':len(raw_gt),'wikimedia':len(raw_wp)},
             'notices':warnings, 'interpretation':'Archivage & profilage seulement — aucune base nette creee et aucun entrainement.'}
    if root/'05_audits' not in root.iterdir(): (root/'05_audits').mkdir(exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out=root/'05_audits'/f'preclean_audit_{stamp}.json'
    with out.open('x',encoding='utf-8') as f: json.dump(payload,f,ensure_ascii=False,indent=2)
    md=root/'05_audits'/f'preclean_audit_{stamp}.md'
    lines=[f'# SILLAGE — Audit de préparation au nettoyage ({stamp})','',
           f'- Manifeste: `{payload["manifest"]}`',
           f'- Entrées prévues: **{len(records)}**',
           f'- SHA-256 revérifiés: **{not a.skip_hash}**',
           f'- Anomalies d’intégrité: **{len(failures)}**','',
           '## Fichiers profilés','']
    for name,s in summaries.items():
        if name=='japan_caa_staging_files':
            lines.append(f'- `{name}` : {len(s)} fichiers listés')
        elif 'error' in s:
            lines.append(f'- `{name}` : **ERREUR** `{s["error"]}`')
        else:
            details=[]
            for k in ('rows','distinct_concepts','distinct_series','distinct_pilot_concepts',
                      'distinct_barcodes','distinct_food_codes','min_month','max_month'):
                if k in s: details.append(f'{k}={s[k]}')
            lines.append(f'- `{name}` : ' + ', '.join(details))
    lines.extend(['','## Alertes','']+[f'- {w}' for w in warnings])
    if failures: lines.extend(['','## Problèmes de copie','']+[f'- {s}' for s in failures])
    with md.open('x',encoding='utf-8') as f: f.write('\n'.join(lines)+'\n')
    print('\n=== SILLAGE PRE-CLEAN AUDIT ===')
    print('Manifest:',manifest.name)
    print('Planned:',len(records))
    print('Copy statuses:', dict(counts))
    print('Integrity failures:',len(failures))
    print('SHA256 checked:',not a.skip_hash)
    for name,s in summaries.items():
        if name=='japan_caa_staging_files': print('japan_caa files:',len(s));continue
        if 'error' in s: print(f'{name}: ERROR {s["error"]}'); continue
        print(f'{name}: {s["rows"]} rows; '+ ', '.join(f'{k}={s[k]}' for k in ('distinct_concepts','distinct_series','distinct_pilot_concepts','distinct_barcodes','distinct_food_codes') if k in s))
    print('Original raw export count in MASTER: Google Trends',len(raw_gt),'/ Wikimedia',len(raw_wp))
    print('JSON_REPORT:',out)
    print('MD_REPORT:',md)
    print('No raw files modified. No merge. No model training. No Git.')
    return 1 if failures else 0

if __name__ == '__main__': sys.exit(main())

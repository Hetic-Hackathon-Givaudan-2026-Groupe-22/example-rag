#!/usr/bin/env python3
"""SILLAGE: audit then safely copy curated local source files, without replacing anything.

Usage from any directory:
  py -3.12 SILLAGE_DATA_MASTER_V1/tools/sillage_master_setup_v1.py audit
  py -3.12 SILLAGE_DATA_MASTER_V1/tools/sillage_master_setup_v1.py copy

This script never modifies its source trees and never calls Git or model training.
"""
import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile

HOME = Path(__file__).resolve().parents[1]
DEFAULT_PROJECT = HOME.parent
DIRS = [
    '00_registry/candidates',
    '01_raw/google_trends', '01_raw/wikimedia',
    '01_raw/open_food_facts/bulk_20261130',
    '01_raw/japan/mext_20261130',
    '01_raw/japan/caa_20261130/original_csv',
    '02_staging/google_trends/legacy_m3',
    '02_staging/wikimedia/legacy_archives',
    '02_staging/open_food_facts/pilot20',
    '02_staging/open_food_facts/ingredient_graph',
    '02_staging/japan/mext_20261130',
    '02_staging/japan/mext_20261130/import_run_20261130T140328Z',
    '02_staging/japan/caa_20261130/import_run_20261130_99d3b693',
    '03_clean/historical_signals', '03_clean/products',
    '03_clean/regulatory_filings', '03_clean/food_reference',
    '04_master/concepts', '04_master/concept_aliases',
    '04_master/signals_monthly', '04_master/products',
    '04_master/concept_product_links', '04_master/regulatory_filings',
    '04_master/food_reference', '04_master/provenance',
    '05_audits', '06_exports', '07_manifests',
    '99_quarantine/korea_c002_public_sample',
    '99_quarantine/legacy_unreconciled_2196',
    '99_quarantine/supermetrics_exploratory',
]

@dataclass(frozen=True)
class Item:
    group: str
    source: Path
    dest_rel: Path
    importance: str


def add(items, root, group, source_rel, dest_rel, importance='required'):
    source = root / source_rel
    dest = Path(dest_rel)
    if dest.is_absolute() or '..' in dest.parts:
        raise ValueError(f'Unsafe destination: {dest}')
    items.append(Item(group, source, dest, importance))


def list_items(root):
    items = []
    add(items,root,'google_trends','example-rag-social/sillage-ml/m3_forecasting/data/processed/m3_30_foods_geo_2019_2026.csv',
        '02_staging/google_trends/legacy_m3/m3_30_foods_geo_2019_2026.csv')
    wp='example-rag-social/sillage-ml/m1_detector/artifacts/wikipedia/20261112_wikipedia_lot01_m1_v03'
    for ext in ('csv','json'):
        add(items,root,'wikipedia',f'{wp}/signals.{ext}',
            f'02_staging/wikimedia/legacy_archives/20261112_lot01/signals.{ext}')
    off='SILLAGE_OFF_BULK_V2'
    add(items,root,'open_food_facts',f'{off}/bulk_off_input/en.openfoodfacts.org.products.csv.gz',
        '01_raw/open_food_facts/bulk_20261130/en.openfoodfacts.org.products.csv.gz','large_bulk')
    for name in ('off_product_candidates.csv','coverage_concepts.csv','coverage_markets.csv','qa_summary.json'):
        add(items,root,'open_food_facts',f'{off}/output/off_bulk_20/{name}',
            f'02_staging/open_food_facts/pilot20/{name}','optional')
    ig=root/off/'output'/'off_ingredient_graph_20'
    if ig.is_dir():
        for p in sorted(ig.rglob('*')):
            if p.is_file() and p.suffix.lower() in ('.csv','.json','.txt'):
                rel=p.relative_to(ig)
                add(items,root,'open_food_facts',p.relative_to(root),
                    Path('02_staging/open_food_facts/ingredient_graph')/rel,'optional')
    add(items,root,'catalogue_pilot','SILLAGE_LOCAL_MARKETS_V1/config/pilot20_candidates.csv',
        '00_registry/candidates/pilot20_candidates_local_markets.csv')
    add(items,root,'catalogue_pilot','SILLAGE_DATA_ENRICHMENT_V1/config/concept_v4_mapping_to_review.csv',
        '00_registry/candidates/concept_v4_mapping_to_review.csv')
    add(items,root,'source_rights','SILLAGE_LOCAL_MARKETS_V1/config/source_rights_register.csv',
        '00_registry/candidates/source_rights_register_local_original.csv','optional')
    jp='SILLAGE_LOCAL_MARKETS_V1'
    add(items,root,'japan_mext',f'{jp}/input/japan_mext/original/20260327-mxt_kagsei-mext-000029402_02.xlsx',
        '01_raw/japan/mext_20261130/20260327-mxt_kagsei-mext-000029402_02.xlsx')
    add(items,root,'japan_mext',f'{jp}/input/japan_mext/mext_food_composition_MASTER.csv',
        '02_staging/japan/mext_20261130/mext_food_composition_MASTER.csv')
    add(items,root,'japan_mext',f'{jp}/config/field_map_jp_mext_ACTUAL.json',
        '02_staging/japan/mext_20261130/field_map_jp_mext_ACTUAL.json')
    mr=Path(jp)/'output/japan_mext/20261130T140328Z_jp_mext_fooddb_07e33559'
    for rel in ('manifest.json','normalized_candidates.csv','qa_summary.json','raw/response_001.bin'):
        add(items,root,'japan_mext',mr/rel,Path('02_staging/japan/mext_20261130/import_run_20261130T140328Z')/rel)
    caa_input=root/jp/'input/japan_caa/original'
    prefix='機能性表示食品全届出一覧20261130_'
    for i in range(1,11):
        primary=caa_input/f'{prefix}{i}.csv'
        fallback=caa_input/f'{prefix}{i}(1).csv'
        candidate=primary if primary.exists() or not fallback.exists() else fallback
        add(items,root,'japan_caa',candidate.relative_to(root),
            f'01_raw/japan/caa_20261130/original_csv/{prefix}{i}.csv')
    cr=Path(jp)/'output/japan_caa/run_20261130_99d3b693'
    caa_dir=root/cr
    if caa_dir.is_dir():
        for p in sorted(caa_dir.rglob('*')):
            if p.is_file() and p.suffix.lower() in ('.csv','.json','.txt','.bin','.md'):
                rel=p.relative_to(caa_dir)
                add(items,root,'japan_caa',p.relative_to(root),
                    Path('02_staging/japan/caa_20261130/import_run_20261130_99d3b693')/rel)
    else:
        add(items,root,'japan_caa',cr/'manifest.json',
            '02_staging/japan/caa_20261130/import_run_20261130_99d3b693/manifest.json','optional')
    # Do not copy Korean API demo records until their precise run directory and status are verified.
    return items


def sha256_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def safe_copy_verified(src, dest):
    """Copy and verify; atomically publish without replacing existing files."""
    if dest.exists():
        if not dest.is_file():
            return ('CONFLICT_NOT_A_FILE','','')
        sh=sha256_file(src)
        dh=sha256_file(dest)
        return ('ALREADY_PRESENT_VERIFIED' if sh == dh else 'CONFLICT_DIFFERENT_HASH',sh,dh)
    free=shutil.disk_usage(dest.parent).free
    size=src.stat().st_size
    if free < size + 64*1024*1024:
        return ('INSUFFICIENT_DISK_SPACE','','')
    src_hash=hashlib.sha256()
    fd, tmp=tempfile.mkstemp(prefix='.sillage_copy_in_progress_',dir=str(dest.parent))
    temp_path=Path(tmp)
    try:
        with os.fdopen(fd,'wb') as w, src.open('rb') as r:
            for block in iter(lambda:r.read(8*1024*1024), b''):
                w.write(block)
                src_hash.update(block)
            w.flush()
            os.fsync(w.fileno())
        src_digest=sha256_file(src)  # detect modifications during copying
        tmp_digest=sha256_file(temp_path)
        if not (src_digest == src_hash.hexdigest() == tmp_digest):
            return ('HASH_MISMATCH_NOT_PUBLISHED',src_digest,tmp_digest)
        try:
            os.link(temp_path,dest)  # atomic, fails rather than overwriting
        except FileExistsError:
            dh=sha256_file(dest) if dest.is_file() else ''
            return ('ALREADY_PRESENT_VERIFIED' if dh==tmp_digest else 'CONFLICT_DIFFERENT_HASH',src_digest,dh)
        dh=sha256_file(dest)
        if dh != src_digest:
            return ('CRITICAL_VERIFY_FAILED',src_digest,dh)
        return ('COPIED_VERIFIED',src_digest,dh)
    finally:
        # Only delete the script's own unpublished temporary copy, never source or destination.
        temp_path.unlink(missing_ok=True)


def csv_export(filepath, records):
    cols=['group','status','source','destination','size_bytes','source_sha256','destination_sha256','importance','note']
    with filepath.open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols)
        w.writeheader()
        w.writerows(records)


def main():
    parser=argparse.ArgumentParser(description='SILLAGE inventaire et copie sans écrasement')
    parser.add_argument('mode',choices=('audit','copy'),help='audit: sans copie; copy: copies + SHA256')
    parser.add_argument('--project-root',type=Path,default=DEFAULT_PROJECT,help='dossier Givaudan')
    parser.add_argument('--include-off-bulk',action='store_true',help='inclure le fichier OFF compressé de ~1,55 Go lors de copy')
    args=parser.parse_args()
    root=args.project_root.resolve()
    master=root/'SILLAGE_DATA_MASTER_V1'
    if master != HOME:
        print(f'ATTENTION : dossier prévu {master}, script situé dans {HOME}',file=sys.stderr)
        sys.exit(2)
    if not root.is_dir():
        sys.exit(f'Racine absente: {root}')
    for d in DIRS:
        (master/d).mkdir(parents=True,exist_ok=True)
    items=list_items(root)
    ts=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    records=[]
    sizes=0
    counts={}
    for item in items:
        dest=master/item.dest_rel
        source=item.source
        s=str(source)
        d=str(dest)
        note=''
        sh=''
        dh=''
        if not source.is_file():
            status='MISSING_SOURCE'
        else:
            size=source.stat().st_size
            sizes+=size
            if args.mode=='copy':
                if item.importance=='large_bulk' and not args.include_off_bulk:
                    status='DEFERRED_BULK_USE_--include-off-bulk'
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    status,sh,dh=safe_copy_verified(source,dest)
            else:
                status='FOUND_PLANNED'
                if dest.exists():
                    status='DEST_EXISTS_NOT_VERIFIED'
            if 'japan_caa'==item.group and 'original_csv' in str(item.dest_rel):
                note='One CSV per declared batch; source _1(1) fallback permitted'
        row=dict(group=item.group,status=status,source=s,destination=d,
                 size_bytes=source.stat().st_size if source.is_file() else '',
                 source_sha256=sh,destination_sha256=dh,importance=item.importance,note=note)
        records.append(row)
        counts[status]=counts.get(status,0)+1
    filename=(f'inventory_pre_copy_{ts}.csv' if args.mode=='audit' else f'copy_manifest_{ts}.csv')
    out=master/('05_audits' if args.mode=='audit' else '07_manifests')/filename
    csv_export(out,records)
    stable=master/'00_registry/source_inventory.csv'
    if not stable.exists():
        csv_export(stable,records)  # snapshot ONLY on first run: no overwrite
    print(f'\nMODE: {args.mode.upper()}')
    print(f'PROJET: {root}')
    print(f'BASE: {master}')
    print(f'FICHIERS PLANIFIES: {len(items)}')
    print(f'TAILLE SOURCES TROUVEES (approximative): {sizes/1024**3:.2f} Gio')
    for key in sorted(counts):
        print(f'  {key}: {counts[key]}')
    print(f'RAPPORT: {out}')
    print('NOTES: originaux intacts; pas de Git; pas de modèles.\n')
    missing=[x for x in records if x['status']=='MISSING_SOURCE']
    if missing:
        print('SOURCES NON TROUVEES (a localiser, ne pas inventer):')
        for x in missing[:30]:
            print('  -',Path(x['source']).relative_to(root))
    if args.mode=='audit':
        print('\nETAPE SUIVANTE: lire ce rapport avant toute copie.')
    else:
        errors=[k for k in counts if k not in ('COPIED_VERIFIED','ALREADY_PRESENT_VERIFIED','MISSING_SOURCE','DEFERRED_BULK_USE_--include-off-bulk')]
        if errors:
            sys.exit(3)

if __name__=='__main__':
    main()

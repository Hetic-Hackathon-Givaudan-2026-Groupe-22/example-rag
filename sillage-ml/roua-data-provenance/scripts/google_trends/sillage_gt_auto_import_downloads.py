#!/usr/bin/env python3
"""SILLAGE Google Trends: recognise official Explore CSVs in Downloads, copy into batch folder.

No network requests, no browser automation, no changes to downloaded originals.
Usage (Windows Git Bash):
 py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_auto_import_downloads.py --market US --watch
 py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_auto_import_downloads.py --market US --once
Stop watch with Ctrl+C. Then run the original ...batch_import.py assemble --root .
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict

from sillage_gt_150_batch_import import load_csv, norm, strip_label, csv_grid, parse_source

MARKET_LABELS = {
    'US': ['united states', 'états-unis', 'estados unidos', 'usa'],
    'FR': ['france', 'frankreich'],
    'JP': ['japan', 'japon', '日本'],
    'KR': ['south korea', 'corée du sud', 'corea del sur', '대한민국', 'republic of korea'],
    'AE': ['united arab emirates', 'émirats arabes unis', 'الإمارات العربية المتحدة', 'uae'],
}

def digest(path:Path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def header_geo(headers):
    """Optional declared geographical label in all five headers; return country or None.
    Reject inconsistent or unrecognised suffix labels, do not infer market from filename.
    """
    suffixes=[]
    for h in headers:
        m=re.search(r':\s*\(([^()]*)\)\s*$',h)
        if m:suffixes.append(norm(m.group(1)))
    if not suffixes:
        return None, None
    if len(suffixes)!=len(headers) or len(set(suffixes))!=1:
        return None,'AMBIGUOUS_GEOGRAPHY_IN_HEADERS'
    s=suffixes[0]
    for geo,names in MARKET_LABELS.items():
        if s in [norm(x) for x in names]:return geo,None
    return None,'UNKNOWN_GEOGRAPHY_IN_HEADERS: '+s

def load_plan(kit:Path):
    plan=load_csv(kit/'04_PLAN_EXPORT_COMPARAISON_5_TERMES.csv')
    details=load_csv(kit/'05_CORRESPONDANCE_COLONNES_ET_CONCEPTS.csv')
    by_id=defaultdict(list)
    for x in details:by_id[x['batch_id']].append((x['topic_id'],x['query']))
    assert len(plan)==115 and len(details)==575
    for p in plan:
        wanted=[norm(x[1]) for x in by_id[p['batch_id']]]
        p['_ordered_terms']=tuple(wanted)
    return plan,by_id

def identify_batch(path:Path,market:str,plan,details):
    try:
        rows,idx=csv_grid(path)
    except (UnicodeError, OSError, csv.Error) as e:
        return None,('UNREADABLE_CSV '+str(e))
    if idx is None:return None,'NO_GOOGLE_MONTH_HEADER'
    headers=rows[idx]
    if len(headers)<6:return None,'NOT_A_FIVE_TERM_COMPARISON'
    # Only 5 real term columns; extra isPartial / Is partial data indicator ignored.
    term_headers=[h for h in headers[1:] if h.strip() and norm(h).replace(' ','')!='ispartial']
    if len(term_headers)!=5:return None,'NOT_FIVE_TERM_COLUMNS'
    got_geo,err=header_geo(term_headers)
    if err:return None,err
    if got_geo and got_geo!=market:
        return None,'WRONG_COUNTRY_FILE: Google headers='+got_geo+' expected='+market
    terms=tuple(norm(strip_label(x)) for x in term_headers)
    matched=[x for x in plan if x['market']==market and x['_ordered_terms']==terms]
    if len(matched)!=1:
        return None,'UNKNOWN_OR_REORDERED_FIVE_TERMS: '+','.join(terms)
    match=matched[0]
    # Strict technical validation from current importer before copying.
    parsed,errors,valid_header=parse_source(path,details[match['batch_id']])
    if not valid_header:return None,'FAILED_EXISTING_IMPORTER_HEADER_QA'
    total=sum(len(x) for x in parsed.values())
    if total<5:return None,'NO_VALID_MONTHLY_OBSERVATIONS'
    return match, 'MARKET_CONFIRMED' if got_geo else 'MARKET_FROM_USER_FLAG_ONLY_CHECK_UI'

def append_log(kit,row):
    p=kit/'AUTO_IMPORT_JOURNAL.csv'
    fields=['utc_time','source_filename','dest_filename','market','batch_id','source_sha256','market_evidence','action']
    with p.open('a',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields)
        if p.stat().st_size==0:w.writeheader()
        w.writerow(row)

def scan_once(args,kit,plan,details,handled):
    done=0
    locations=[args.downloads,kit/'raw_batches'/args.market]
    candidates=[p for folder in locations if folder.is_dir() for p in folder.glob('*.csv')]
    for source in sorted(candidates,key=lambda p:p.stat().st_mtime):
        # Google Trends normally calls these files multiTimeline.csv, multiTimeline (1).csv, ...
        # Also accept a CSV downloaded directly into raw_batches/US as in the user's screenshot.
        if not source.name.casefold().startswith('multitimeline'):
            continue
        try:
            st=source.stat();signature=(source,st.st_size,st.st_mtime_ns)
            if signature in handled:continue
            # Ignore files that may still be in the process of download.
            if st.st_size==0 or time.time()-st.st_mtime < 1.5:continue
            match,reason=identify_batch(source,args.market,plan,details)
            if match is None:
                print('IGNORÉ:',source.name,reason,flush=True)
                handled.add(signature);continue
            dest=kit/'raw_batches'/args.market/match['download_filename']
            dest.parent.mkdir(parents=True,exist_ok=True)
            sha=digest(source)
            if dest.exists():
                if digest(dest)==sha:
                    handled.add(signature)
                    print('DÉJÀ IMPORTÉ:',source.name,'=>',dest.name,flush=True)
                    continue
                print('CONFLIT (rien écrasé):',source.name,'=>',dest.name,flush=True)
                handled.add(signature);continue
            # Copy (never move) and re-check checksum before moving into final place.
            tmp=dest.with_suffix('.csv.part')
            if tmp.exists():
                print('PARTIEL PRÉSENT — arrêt pour :',dest.name,flush=True)
                handled.add(signature);continue
            try:
                shutil.copy2(source,tmp)
                if digest(tmp)!=sha:raise IOError('checksum differs after copy')
                os.replace(tmp,dest)
            finally:
                if tmp.exists():tmp.unlink()
            row={
                'utc_time':datetime.now(timezone.utc).isoformat(),
                'source_filename':source.name,'dest_filename':dest.name,
                'market':args.market,'batch_id':match['batch_id'],
                'source_sha256':sha,'market_evidence':reason,'action':'COPIED',
            }
            append_log(kit,row)
            handled.add(signature)
            done+=1
            print('IMPORTÉ:',source.name,'=>',dest.relative_to(kit), '['+reason+']',flush=True)
        except (OSError, UnicodeError, csv.Error, ValueError) as e:
            print('ERREUR NON DESTRUCTIVE:',source.name,type(e).__name__,str(e),flush=True)
    return done

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--market',required=True,choices=['US','FR','JP','KR','AE'],help='Market selected in the Trends Explore UI')
    p.add_argument('--downloads',type=Path,default=Path.home()/'Downloads')
    z=p.add_mutually_exclusive_group()
    z.add_argument('--watch',action='store_true',help='Monitor Downloads while you click export in the official UI')
    z.add_argument('--once',action='store_true',help='Organize existing downloaded CSVs once (default)')
    p.add_argument('--poll',type=float,default=2.0)
    args=p.parse_args()
    if not args.downloads.is_dir():
        print('ERROR: Downloads folder missing:',args.downloads,file=sys.stderr);return 2
    kit=Path(__file__).resolve().parent
    plan,details=load_plan(kit)
    handled=set()
    print('SILLAGE auto-import local — AUCUN ACCÈS RÉSEAU, AUCUNE EXTRACTION AUTOMATIQUE',flush=True)
    print('Dossier téléchargements :',args.downloads,flush=True)
    print('Marché choisi :',args.market,flush=True)
    print('Copies dans :',kit/'raw_batches'/args.market,flush=True)
    print('Détecte aussi les multiTimeline.csv déjà présents dans ce dossier.',flush=True)
    print('Aucun fichier existant n’est écrasé. Les fichiers d’origine restent dans Téléchargements.',flush=True)
    if args.watch:print('Surveillance active. Télécharge les exports officiels; Ctrl+C pour arrêter.',flush=True)
    n=0
    try:
        while True:
            n+=scan_once(args,kit,plan,details,handled)
            if not args.watch:break
            time.sleep(max(1,args.poll))
    except KeyboardInterrupt:print('\nSurveillance arrêtée.',flush=True)
    print('Nouveaux fichiers copiés pendant cette exécution :',n,flush=True)
    print('Etape suivante : py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_150_batch_import.py assemble --root .',flush=True)
    return 0

if __name__=='__main__':sys.exit(main())

#!/usr/bin/env python3
"""SILLAGE G22 - append-only Google Trends 60 topic enrichment, no source overwrites.
Modes:
  status: inspect source V1 and raw collection progress.
  collect: OPTIONAL attempt using unofficial pytrends; stops on provider 429/403.
  assemble: read existing downloaded CSVs + historical DB, produce separate checked exports.
Official Google Trends API alpha is access-controlled; manual UI CSVs can also be imported.
"""
from __future__ import annotations
import argparse,csv,datetime,hashlib,json,os,re,sqlite3,sys,time,urllib.parse
from collections import Counter,defaultdict
from pathlib import Path

COUNTRIES=('FR','US','JP','KR','AE')
START='2019-01-01'
END='2026-10-31'
END_MONTH='2026-10-01'
COLUMNS=('topic_id','country_iso2','period_start','value','frequency','metric','source','normalization_scope_id','source_url','query_original','raw_file','raw_sha256','is_synthetic','qa_status','qa_flags')
M1_COLUMNS=('ingredient','country','date','source','metric','value','normalization_scope','is_synthetic','source_url','topic_id','qa_status')


def read_dicts(path):
    with Path(path).open('r',encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def dumpcsv(path,cols,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');w.writeheader();w.writerows(rows)

def dumpjson(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def find_master(root):
    root=Path(root)
    options=sorted(root.glob('SILLAGE_DATA_MASTER_V1/04_master/global_v3/FULL_*/sillage_global_evidence_v3.sqlite'),reverse=True)
    options += sorted(root.glob('SILLAGE_DATA_MASTER_V1/04_master/build_*/sillage_data_master.sqlite'),reverse=True)
    options += [root/'sillage_data_master.sqlite']
    for f in options:
        if f.is_file():return f
    raise FileNotFoundError('Base master V3/V1 absente dans '+str(root)+'. Utiliser --master chemin.sqlite')

def legacy_rows(master):
    p=Path(master).resolve()
    c=sqlite3.connect('file:'+urllib.parse.quote(p.as_posix(),safe='/:')+'?mode=ro',uri=True)
    c.row_factory=sqlite3.Row
    try:
        if not c.execute("select name from sqlite_master where name='google_trends' and type='table'").fetchone():
            raise ValueError('Table google_trends absente')
        cols={x[1] for x in c.execute('pragma table_info(google_trends)')}
        required={'topic_id','country_iso2','period_start','value','frequency','source','normalization_scope_id','source_url','query_original','is_synthetic'}
        if not required<=cols:raise ValueError('Champs historiques manquants : '+str(required-cols))
        return [dict(x) for x in c.execute('select * from google_trends order by topic_id,country_iso2,period_start')]
    finally: c.close()

def check_catalogue(catalogue,original):
    got={c['topic_id'] for c in catalogue}
    if len(catalogue)!=60 or len(got)!=60:raise RuntimeError('Catalogue non unique ou pas 60 concepts')
    v1={r['topic_id'] for r in original}
    if len(v1)!=30:raise RuntimeError(f'La base historique n a pas 30 concepts mais {len(v1)}. Examen obligatoire.')
    if got&v1:raise RuntimeError('Collision avec V1 : '+str(got&v1))
    return v1

def raw_path(kit,topic,geo):return kit/'raw_downloads'/f'GT__{topic}__{geo}.csv'

def all_jobs(kit):
    rows=read_dicts(kit/'PLAN_300_SERIES_5_MARCHES.csv')
    if len(rows)!=300:raise RuntimeError('Plan != 300')
    return rows

def print_status(args,kit,catalogue,jobs):
    master=Path(args.master) if args.master else find_master(args.root)
    historical=legacy_rows(master)
    legacy=check_catalogue(catalogue,historical)
    found=[j for j in jobs if raw_path(kit,j['topic_id'],j['country_iso2']).is_file()]
    print('V1 intacte :',len(legacy),'concepts,',len(historical),'lignes; source',master)
    print('V2 catalogue :',len(catalogue),'nouveaux concepts sans collision.')
    print('CSV réels disponibles :',len(found),'sur',len(jobs),'series planifiées.')
    print('Pas de collecte automatique lors de la commande status.')


def collect(args,kit,catalogue,jobs):
    master=Path(args.master) if args.master else find_master(args.root)
    check_catalogue(catalogue,legacy_rows(master))
    try:
        from pytrends.request import TrendReq
    except ImportError:
        sys.exit('pytrends non installé. Optionnel : py -3.12 -m pip install pytrends. Sinon exporter les CSV depuis Explore dans raw_downloads/.')
    except Exception as e:
        sys.exit('Import pytrends impossible: '+repr(e))
    print('AVERTISSEMENT: client pytrends NON officiel, peut etre bloque. Aucune tentative de contourner 403/429.')
    print('Le code conservera uniquement les CSV retournés, dans un dossier neuf, sans toucher V1.')
    (kit/'raw_downloads').mkdir(exist_ok=True)
    errors=[];done=0;skipped=0;attempts=0
    progress=kit/'COLLECTE_ETAT_LOCAL.json'
    for j in jobs:
        if attempts>=args.max_series:break
        t,g,q=j['topic_id'],j['country_iso2'],j['query_original_candidate']
        dst=raw_path(kit,t,g)
        if dst.exists():skipped+=1;continue
        attempts+=1
        try:
            # One exact query / country per independent normalization scope.
            client=TrendReq(hl='en-US',tz=0,retries=0,backoff_factor=0,timeout=(10,40))
            client.build_payload([q],cat=0,timeframe=f'{START} {END}',geo=g,gprop='')
            df=client.interest_over_time()
            if df is None or df.empty:
                errors.append({'topic':t,'geo':g,'status':'NO_DATA','message':'Empty response; not zero data'});print('SANS DONNEES:',t,g)
            else:
                if q not in df.columns:
                    raise RuntimeError('Colonne de recherche absente de la reponse: '+repr(list(df.columns)))
                tmp=dst.with_suffix('.part')
                df.to_csv(tmp,index_label='date',encoding='utf-8-sig')
                tmp.rename(dst)
                done+=1
                print(f'OK {t}/{g}: {len(df)} lignes => {dst.name}',flush=True)
        except Exception as e:
            name=type(e).__name__;description=str(e)[:600]
            errors.append({'topic':t,'geo':g,'status':'ERROR','type':name,'message':description})
            print('ERREUR',t,g,name,description,flush=True)
            # Respect a provider denial/rate limit; no proxies, rotating identities, or repeated retries.
            if '429' in description or '403' in description or 'TooManyRequests' in name:
                print('ARRET: refus / limitation du fournisseur. Ne pas contourner. Import CSV depuis UI si possible.')
                dumpjson(progress,{'status':'STOPPED_PROVIDER_RESTRICTION','fetched_this_run':done,'requests_attempted':attempts,'skipped_existing':skipped,'errors':errors})
                return 2
        dumpjson(progress,{'status':'IN_PROGRESS','fetched_this_run':done,'requests_attempted':attempts,'skipped_existing':skipped,'errors':errors})
        if args.pause>0: time.sleep(args.pause)
    dumpjson(progress,{'status':'COLLECTOR_ATTEMPT_FINISHED_NOT_RELEASE','fetched_this_run':done,'requests_attempted':attempts,'skipped_existing':skipped,'errors':errors})
    print('Fin de tentative. Lancer assemble. La collecte n est pas necessairement complete.')
    return 0


def parse_gt_csv(path,expected_query):
    """Parse single-term Explore export or a pytrends one-term CSV, without guessing periods/columns."""
    p=Path(path)
    with p.open('r',encoding='utf-8-sig',newline='') as f: lines=list(csv.reader(f))
    head_i=None
    for i,row in enumerate(lines[:25]):
        if not row:continue
        key=row[0].strip().lower().lstrip('\ufeff')
        if key in ('date','month','mois','year','semaine','week','月') and len(row)>=2:
            head_i=i;break
    if head_i is None: return [],[{'issue':'HEADER_NOT_RECOGNIZED','line':''}]
    headers=[x.strip() for x in lines[head_i]]
    ispartial_idx=next((i for i,h in enumerate(headers) if h.lower().replace(' ','')=='ispartial'),None)
    cols=[i for i,h in enumerate(headers) if i>0 and i!=ispartial_idx and h.strip()]
    if len(cols)!=1: return [],[{'issue':'EXPECTED_SINGLE_TERM_COLUMN','line':str(head_i+1),'columns':repr(headers)}]
    idx=cols[0]
    # Never attach observations to the wrong concept: exact search term must match.
    label=re.sub(r':\s*\([^)]*\)\s*$', '',headers[idx]).strip()
    normalize=lambda x:' '.join(x.casefold().split())
    if normalize(label)!=normalize(expected_query):
        return [],[{'issue':'SEARCH_QUERY_MISMATCH','line':str(head_i+1),'expected_query':expected_query,'actual_csv_header':headers[idx]}]
    valid=[];bad=[];seen=set()
    for n,row in enumerate(lines[head_i+1:],head_i+2):
        if not any(x.strip() for x in row):continue
        if len(row)<=idx:
            bad.append({'issue':'ROW_TOO_SHORT','line':n});continue
        raw_date=row[0].strip();raw_val=row[idx].strip().replace('\u202f',' ').replace('\xa0',' ')
        month=None
        try:
            if re.fullmatch(r'\d{4}-\d{2}-01',raw_date):month=raw_date
            elif re.fullmatch(r'\d{4}-\d{2}',raw_date):month=raw_date+'-01'
            elif re.fullmatch(r'\d{4}/\d{2}',raw_date):month=raw_date.replace('/','-')+'-01'
            else:
                # ISO timestamp accepted only when exactly the first day of month, no weekly conversion
                m=re.fullmatch(r'(\d{4}-\d{2}-\d{2})\s+.*',raw_date)
                if m and m.group(1).endswith('-01'):month=m.group(1)
            if month: datetime.date.fromisoformat(month)
        except ValueError:month=None
        if month is None:
            bad.append({'issue':'NOT_MONTHLY_OR_INVALID_DATE','line':n,'raw_date':raw_date});continue
        if not START<=month<=END_MONTH:
            bad.append({'issue':'OUT_OF_WINDOW','line':n,'raw_date':raw_date});continue
        if month in seen:
            bad.append({'issue':'DUPLICATE_MONTH','line':n,'raw_date':raw_date});continue
        seen.add(month)
        if ispartial_idx is not None and len(row)>ispartial_idx and row[ispartial_idx].strip().lower() in ('true','1','yes'):
            bad.append({'issue':'PARTIAL_MONTH','line':n,'raw_date':raw_date});continue
        if raw_val.startswith('<') or raw_val=='':
            bad.append({'issue':'CENSORED_OR_MISSING_VALUE','line':n,'raw_value':raw_val,'month':month});continue
        raw_val=raw_val.replace(' ','').replace(',','.')
        try:
            v=float(raw_val)
            if not (0<=v<=100):raise ValueError('outside 0:100')
        except Exception:
            bad.append({'issue':'NOT_VALID_INDEX','line':n,'raw_value':raw_val,'month':month});continue
        valid.append((month,v))
    return valid,bad


def assemble(args,kit,catalogue,jobs):
    master=Path(args.master) if args.master else find_master(args.root)
    hist=legacy_rows(master);v1=check_catalogue(catalogue,hist)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out=Path(args.root)/'SILLAGE_GT_V2_60_RUNS'/f'ASSEMBLAGE_{stamp}'
    if out.exists():raise RuntimeError('Dossier run deja existant, relancer plus tard')
    out.mkdir(parents=True)
    valid=[];rejections=[];file_stats=[];counts=Counter()
    bytopic=defaultdict(set)
    source_files={}
    for j in jobs:
        t,g,q=j['topic_id'],j['country_iso2'],j['query_original_candidate']
        p=raw_path(kit,t,g)
        if not p.is_file():counts['missing_files']+=1;continue
        source_files[f'{t}_{g}']=digest(p)
        vals,bad=parse_gt_csv(p,q)
        rejections.extend({'topic_id':t,'country_iso2':g,**b} for b in bad)
        counts['rejected_rows']+=len(bad)
        if not vals:
            counts['no_valid_rows_files']+=1
            file_stats.append({'topic_id':t,'country_iso2':g,'valid_rows':0,'rejected_rows':len(bad),'status':'NO_VALID_MONTHLY_VALUES','file':p.name})
            continue
        known={m for m,_ in vals}
        expected_month_count=(2026-2019)*12+10
        flags=[]
        if len(known)<expected_month_count: flags.append('INCOMPLETE_MONTHLY_COVERAGE')
        if len(known)<24:flags.append('INSUFFICIENT_HISTORY_LT24')
        if bad:flags.append('ROW_REJECTIONS_REVIEW')
        # Do not label independent scopes as comparable absolute volume.
        scope=f'gt_v2_2019_2026_{t}_{g}_{hashlib.sha256((q+"|"+g).encode()).hexdigest()[:10]}'
        url=j['explore_url']
        for m,v in vals:
            valid.append({'topic_id':t,'country_iso2':g,'period_start':m,'value':f'{v:g}','frequency':'monthly','metric':'search_interest_index','source':'google_trends_Explore_unofficial_or_export','normalization_scope_id':scope,'source_url':url,'query_original':q,'raw_file':p.name,'raw_sha256':source_files[f'{t}_{g}'],'is_synthetic':'false','qa_status':'QUARANTINE' if flags else 'TECHNICAL_QA_PASSED_BUSINESS_UNVERIFIED','qa_flags':';'.join(flags+(['ZERO_IS_RELATIVE_INDEX_NOT_NO_INTEREST'] if v==0 else []))})
        bytopic[t].add(g)
        file_stats.append({'topic_id':t,'country_iso2':g,'valid_rows':len(vals),'rejected_rows':len(bad),'status':'CHECK_REQUIRED' if flags else 'TECHNICAL_QA_PASSED','file':p.name})
    valid.sort(key=lambda r:(r['topic_id'],r['country_iso2'],r['period_start']))
    pairs=Counter((r['topic_id'],r['country_iso2'],r['period_start']) for r in valid)
    if any(n>1 for n in pairs.values()):raise RuntimeError('Observations en doublon apres import. Abandon sans livrer.')
    # Historic rows are copied exactly at source semantics; no editing the SQLite database.
    hrows=[]
    for r in hist:
        hrows.append({'topic_id':r['topic_id'],'country_iso2':r['country_iso2'],'period_start':r['period_start'],'value':r['value'],'frequency':r['frequency'],'metric':'search_interest_index','source':r['source'],'normalization_scope_id':r['normalization_scope_id'],'source_url':r['source_url'],'query_original':r['query_original'],'raw_file':r.get('raw_file',''),'raw_sha256':'','is_synthetic':str(r['is_synthetic']).lower(),'qa_status':r.get('qa_status','LEGACY_QUALITY_NOT_REASSESSED'),'qa_flags':r.get('qa_reasons','')})
    merged=hrows+valid
    dumpcsv(out/'01_GOOGLE_TRENDS_HISTORIQUE_30_REFERENCE_COPIE.csv',COLUMNS,hrows)
    dumpcsv(out/'02_GOOGLE_TRENDS_NOUVEAUX_60_PARTIEL.csv',COLUMNS,valid)
    dumpcsv(out/'03_GOOGLE_TRENDS_30_PLUS_NOUVEAUX_JOINTURE_TECHNIQUE.csv',COLUMNS,merged)
    m1=[]
    for r in merged:
        if not re.fullmatch(r'\d+(?:\.\d+)?',str(r['value'])):continue
        m1.append({'ingredient':r['topic_id'],'country':r['country_iso2'],'date':r['period_start'],'source':r['source'],'metric':r['metric'],'value':r['value'],'normalization_scope':r['normalization_scope_id'],'is_synthetic':r['is_synthetic'],'source_url':r['source_url'],'topic_id':r['topic_id'],'qa_status':r['qa_status']})
    dumpcsv(out/'04_M1_LONG_FORMAT_CANDIDAT_NON_VALIDE.csv',M1_COLUMNS,m1)
    dumpcsv(out/'05_LIGNES_REJETEES_NOUVELLES.csv',list(dict.fromkeys(k for b in rejections for k in b)) or ['topic_id','issue','line'],rejections)
    dumpcsv(out/'06_CONTROLE_SERIES.csv',['topic_id','country_iso2','valid_rows','rejected_rows','status','file'],file_stats)
    coverage={q:len(bytopic[q]) for q in sorted(bytopic)}
    complete_topics=sorted(t for t,c in coverage.items() if c==5)
    report={'status':'TECHNICAL_ASSEMBLY_NOT_FINAL_RELEASE','is_release_ready':False,'source_master_readonly':str(master),'existing_rows_preserved':len(hrows),'existing_topic_count':len(v1),'new_topics_target':60,'new_topics_with_any_collected_series':len(coverage),'new_topics_with_all_5_countries':len(complete_topics),'new_valid_monthly_rows':len(valid),'combined_rows':len(merged),'new_series_files_planned':len(jobs),'new_series_files_present':len(source_files),'new_series_missing':len(jobs)-len(source_files),'rejected_rows':len(rejections),'zero_values_are_relative_not_no_demand':True,'independent_scopes_not_directly_comparable':True,'global_normalization_hindsight_risk':True,'country_distribution':dict(Counter(r['country_iso2'] for r in valid)),'topic_country_coverage':coverage,'raw_sha256_by_series':source_files,'raw_source_rights_need_review':True,'legacy_qa_status_not_reclassified':True,'qa_warnings':['Candidates and market-language queries not manually validated','Google Trends relative indices do not measure sales or demand volumes','Cross-query scopes differ; do not mix into an absolute ranking','Potential hindsight scaling remains; use only retrospective analysis','Data completeness is not established by existence of a product record','Model M2 labels and true prospective validation are out of scope']}
    dumpjson(out/'07_BILAN_ASSEMBLAGE_QA.json',report)
    dumpjson(out/'08_MANIFEST_SHA256.json',{p.name:digest(p) for p in out.glob('*') if p.is_file()})
    print('ASSEMBLAGE TERMINE. Aucun input modifie:',out)
    print('V1',len(hrows),'lignes /',len(v1),'concepts; nouveaux',len(valid),'lignes /',len(coverage),'concepts,',len(source_files),'fichiers pays sur 300')
    print('Statut: NOT RELEASE READY. Livrer a Tech seulement apres controle QA + approbations.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('status','collect','assemble'))
    parser.add_argument('--root',default='.',help='Racine Givaudan avec SILLAGE_DATA_MASTER_V1')
    parser.add_argument('--master',help='Chemin optionnel vers une base master SQLite existante')
    parser.add_argument('--max-series',type=int,default=5,help='Limite de nouvelles requetes collect (defaut 5; 300 pour tout)')
    parser.add_argument('--pause',type=float,default=12.0,help='Pause entre appels autorises; 403/429 provoque arret')
    a=parser.parse_args();kit=Path(__file__).resolve().parent
    catalogue=read_dicts(kit/'CATALOGUE_60_NOUVEAUX_CONCEPTS.csv');jobs=all_jobs(kit)
    if a.mode=='status':print_status(a,kit,catalogue,jobs)
    elif a.mode=='collect':return collect(a,kit,catalogue,jobs)
    elif a.mode=='assemble':assemble(a,kit,catalogue,jobs)
    return 0

if __name__=='__main__':sys.exit(main())

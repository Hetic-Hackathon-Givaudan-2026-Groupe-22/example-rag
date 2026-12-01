#!/usr/bin/env python3
"""SILLAGE — importateur offline, append-only, Google Trends Explore.

Usage:
    py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_150_batch_import.py status --root .
    py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_150_batch_import.py assemble --root .

Does NOT collect online and does NOT modify source/raw files or existing SILLAGE V1/V2/V3.
CSV files have to be downloaded from Trends Explore (subject to Google access/rights).
"""
from __future__ import annotations
import argparse,csv,datetime,hashlib,json,re,sqlite3,sys,unicodedata,urllib.parse
from collections import Counter,defaultdict
from pathlib import Path

START='2019-01-01'; END='2026-10-01'
COUNTRIES=['US','FR','JP','KR','AE']
CORE_FIELDS=['topic_id','country_iso2','period_start','value','frequency','metric','source','normalization_scope_id','source_url','query_original','raw_file','raw_sha256','is_synthetic','qa_status','qa_flags','batch_id']
MONTH_EN={'jan':1,'feb':2,'mar':3,'apr':4,'may':5,'jun':6,'jul':7,'aug':8,'sep':9,'oct':10,'nov':11,'dec':12}
MONTH_FR={'janv':1,'févr':2,'fevr':2,'mars':3,'avr':4,'mai':5,'juin':6,'juil':7,'août':8,'aout':8,'sept':9,'oct':10,'nov':11,'déc':12,'dec':12,'janvier':1,'février':2,'avril':4,'juillet':7,'septembre':9,'octobre':10,'novembre':11,'décembre':12}

def load_csv(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as fh: return list(csv.DictReader(fh))

def write_csv(p,rows,fields):
    with Path(p).open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.DictWriter(fh,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)

def write_json(p,obj): Path(p).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',str(s)).casefold().strip().split())

def strip_label(s):
    # Google Trends frequently appends ': (United States)' or ': (France)' to an exported term.
    s=str(s).strip().lstrip('\ufeff')
    return re.sub(r':\s*\([^)]*\)\s*$', '',s).strip()

def month_parse(s):
    s=str(s).strip().replace('\u202f',' ').replace('\xa0',' ')
    try:
        if re.fullmatch(r'\d{4}-\d{2}',s):
            datetime.date.fromisoformat(s+'-01');return s+'-01'
        if re.fullmatch(r'\d{4}-\d{2}-01',s):
            datetime.date.fromisoformat(s);return s
        if re.fullmatch(r'\d{4}/\d{2}',s):
            return month_parse(s.replace('/','-'))
        if re.fullmatch(r'\d{4}-\d{2}-01\s+\d\d:\d\d:\d\d',s):
            return s[:10]
        if re.fullmatch(r'\d{4}-\d{2}-01\s+00:00:00\+00:00',s):
            return s[:10]
        for fmt in ('%b %Y','%B %Y','%Y %b','%Y %B'):
            try:
                x=datetime.datetime.strptime(s,fmt)
                return x.strftime('%Y-%m-01')
            except ValueError:pass
        m=re.fullmatch(r'([A-Za-zÀ-ÿ]+)\.?\s+(\d{4})',s)
        if m:
            k=m.group(1).casefold().strip('.'); mm=MONTH_FR.get(k) or MONTH_EN.get(k[:3])
            if mm:return f'{int(m.group(2)):04d}-{mm:02d}-01'
    except ValueError:return None
    return None

def csv_grid(p):
    with Path(p).open('r',encoding='utf-8-sig',newline='') as f:
        rows=list(csv.reader(f))
    for i,r in enumerate(rows[:30]):
        if len(r)>=2 and norm(r[0]).strip('.') in {'date','month','mois','year','月','time'}:
            return rows,i
    return rows,None

def parse_source(p,expected):
    """expected is ordered list (topic_id, query); strict casefold query match, no guessed mapping."""
    rows,hi=csv_grid(p)
    if hi is None:return {},[{'issue':'HEADER_NOT_FOUND','raw_file':p.name}],False
    headers=[x.strip() for x in rows[hi]]
    partial_index=next((i for i,k in enumerate(headers) if norm(k).replace(' ','')=='ispartial'),None)
    data_cols=[i for i in range(1,len(headers)) if i!=partial_index and headers[i].strip()]
    if len(data_cols)!=len(expected):
        return {},[{'issue':'EXPECTED_COLUMN_COUNT_MISMATCH','raw_file':p.name,'expected':str(len(expected)),'found':str(len(data_cols)),'header':'|'.join(headers)}],False
    mapped={}
    for idx,(tid,q) in zip(data_cols,expected):
        if norm(strip_label(headers[idx]))!=norm(q):
            return {},[{'issue':'SEARCH_TERM_HEADER_MISMATCH','raw_file':p.name,'topic':tid,'expected':q,'actual':headers[idx]}],False
        mapped[tid]=(idx,q)
    valid={tid:[] for tid,_ in expected};errors=[];seen={tid:set() for tid,_ in expected}
    for line,row in enumerate(rows[hi+1:],hi+2):
        if not row or not any(str(x).strip() for x in row):continue
        dt=month_parse(row[0])
        if dt is None:
            errors.append({'issue':'NOT_MONTHLY_OR_BAD_DATE','raw_file':p.name,'line':line,'raw_date':row[0]});continue
        if not START<=dt<=END:
            # Do not inject future/current incomplete observations into a fixed historical window.
            errors.append({'issue':'OUTSIDE_FIXED_WINDOW','raw_file':p.name,'line':line,'raw_date':row[0]});continue
        if partial_index is not None and len(row)>partial_index and norm(row[partial_index]) in ('true','1','yes','oui'):
            errors.append({'issue':'PARTIAL_MONTH','raw_file':p.name,'line':line,'month':dt});continue
        for tid,(idx,q) in mapped.items():
            if idx>=len(row):
                errors.append({'issue':'SHORT_ROW','raw_file':p.name,'line':line,'topic':tid});continue
            if dt in seen[tid]:
                errors.append({'issue':'DUPLICATE_MONTH','raw_file':p.name,'line':line,'topic':tid,'month':dt});continue
            seen[tid].add(dt)
            raw=row[idx].strip().replace('\u202f','').replace('\xa0','').replace(' ','')
            if raw=='' or raw.startswith('<'):
                errors.append({'issue':'CENSORED_OR_MISSING','raw_file':p.name,'line':line,'topic':tid,'month':dt,'value':raw});continue
            try:
                v=float(raw.replace(',','.'))
                if not 0<=v<=100:raise ValueError('out of range')
            except ValueError:
                errors.append({'issue':'INVALID_INDEX','raw_file':p.name,'line':line,'topic':tid,'month':dt,'value':raw});continue
            valid[tid].append((dt,v))
    return valid,errors,True

def get_master(root,provided):
    if provided:
        p=Path(provided)
        if not p.exists():raise FileNotFoundError(str(p))
        return p
    items=sorted((root/'SILLAGE_DATA_MASTER_V1'/'04_master'/'global_v3').glob('FULL_*/sillage_global_evidence_v3.sqlite'),reverse=True)
    items+=sorted((root/'SILLAGE_DATA_MASTER_V1'/'04_master').glob('build_*/sillage_data_master.sqlite'),reverse=True)
    items += [root/'sillage_data_master.sqlite']
    for p in items:
        if p.is_file():return p
    raise FileNotFoundError('Master SQLite source absent; utiliser --master chemin.sqlite')

def old_rows(master):
    p=Path(master).resolve()
    con=sqlite3.connect('file:'+urllib.parse.quote(p.as_posix(),safe='/:')+'?mode=ro',uri=True)
    con.row_factory=sqlite3.Row
    try:return [dict(x) for x in con.execute('SELECT * FROM google_trends ORDER BY topic_id,country_iso2,period_start')]
    finally:con.close()

def prepare_inputs(root,kit,master_arg):
    one=load_csv(kit/'01_REGISTRE_150_CONCEPTS.csv')
    plan=load_csv(kit/'04_PLAN_EXPORT_COMPARAISON_5_TERMES.csv')
    details=load_csv(kit/'05_CORRESPONDANCE_COLONNES_ET_CONCEPTS.csv')
    one_ids=[x['topic_id'] for x in one]
    assert len(one)==150 and len(set(one_ids))==150,'Registre 150 non valide'
    assert len(plan)==115 and len(details)==575,'Plan de 115 lots/575 termes non valide'
    prevkit=root/'SILLAGE_GT_V2_PLUS_60_2026-12-01'
    if not (prevkit/'PLAN_300_SERIES_5_MARCHES.csv').is_file():
        raise FileNotFoundError('Premier kit manquant: '+str(prevkit))
    oldplan=load_csv(prevkit/'PLAN_300_SERIES_5_MARCHES.csv')
    assert len(oldplan)==300
    master=get_master(root,master_arg);orig=old_rows(master)
    original_ids={x['topic_id'] for x in orig}
    assert len(original_ids)==30 and len(orig)==12784,(len(original_ids),len(orig))
    assert {x['topic_id'] for x in one[:30]}==original_ids
    return master,orig,plan,details,oldplan,prevkit

def get_counts(root,kit,plan,oldplan,prevkit):
    old_present=[]
    for j in oldplan:
        p=prevkit/'raw_downloads'/f"GT__{j['topic_id']}__{j['country_iso2']}.csv"
        if p.is_file():old_present.append(j)
    present=[]
    for j in plan:
        p=kit/'raw_batches'/j['market']/j['download_filename']
        if p.is_file():present.append(j)
    return old_present,present

def status(args,kit,inputs):
    master,orig,plan,details,oldplan,prevkit=inputs
    old_present,batches=get_counts(args.root,kit,plan,oldplan,prevkit)
    topic_count={x['topic_id'] for x in old_present}
    bat_ids={d['topic_id'] for d in details if d['batch_id'] in {b['batch_id'] for b in batches}}
    print('SOURCE HISTORIQUE INTACTE:',len(orig),'observations, 30 concepts. Master:',master)
    print('PREMIER LOT:',len(old_present),'CSV existants sur 300 (pas encore validés ici). Concepts:',len(topic_count))
    print('NOUVEAUX BATCHS 5 TERMES:',len(batches),'CSV sur 115. Concepts représentés:',len(bat_ids))
    print('CATALOGUE CIBLE: 150; plan manquant initial: 115 (55 ancien lot + 60 second lot).')
    print('IMPORTANT: présence de fichier != observation validée. Lancer assemble puis vérifier QA.')

def assemble(args,kit,inputs):
    master,orig,plan,details,oldplan,prevkit=inputs
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out=args.root/'SILLAGE_GT_150_RUNS'/f'ASSEMBLAGE_{stamp}'
    out.mkdir(parents=True,exist_ok=False)
    expected_by_batch=defaultdict(list)
    for d in details: expected_by_batch[d['batch_id']].append((d['topic_id'],d['query']))
    legacy=[]
    for x in orig:
        legacy.append({'topic_id':x['topic_id'],'country_iso2':x['country_iso2'],'period_start':x['period_start'],'value':x['value'],'frequency':x['frequency'],'metric':'search_interest_index','source':x['source'],'normalization_scope_id':x['normalization_scope_id'],'source_url':x['source_url'],'query_original':x['query_original'],'raw_file':x.get('raw_file',''),'raw_sha256':'','is_synthetic':str(x.get('is_synthetic',False)).lower(),'qa_status':x.get('qa_status','LEGACY_UNCHANGED'),'qa_flags':x.get('qa_reasons',''),'batch_id':'LEGACY_V1'})
    data=[];rejections=[];series=[];files=Counter();sourcehash={};pairs=set();dups=0
    def insert(tid,geo,q,values,p,scope,url,source,bid,errors):
        nonlocal dups
        flags=[]
        if len(values)!=94:flags.append('INCOMPLETE_MONTHS')
        if len(values)<36:flags.append('LT36_MONTHS_CNN_REVIEW')
        if any(e.get('topic') in (tid,None,'') for e in errors):flags.append('ROW_REJECTIONS')
        if all(v==0 for _,v in values):flags.append('ALL_ZERO_LOW_SIGNAL')
        h=sourcehash[str(p)];n=0
        for dt,v in values:
            key=(tid,geo,dt)
            if key in pairs:
                dups+=1;continue
            pairs.add(key);n+=1
            data.append({'topic_id':tid,'country_iso2':geo,'period_start':dt,'value':f'{v:g}','frequency':'monthly','metric':'search_interest_index','source':source,'normalization_scope_id':scope,'source_url':url,'query_original':q,'raw_file':str(p),'raw_sha256':h,'is_synthetic':'false','qa_status':'TECHNICAL_QA_CANDIDATE' if not flags else 'QUARANTINE','qa_flags':';'.join(flags),'batch_id':bid})
        series.append({'topic_id':tid,'market':geo,'batch':bid,'observations':n,'rejections':sum(e.get('topic') in (tid,'',None) for e in errors),'coverage_94':n==94,'quality':'CANDIDATE' if not flags else 'REVIEW','flags':';'.join(flags),'source':source})
    # Single-term original imports always take precedence over 5-term batches on the same topic-country.
    for j in oldplan:
        tid,g,q=j['topic_id'],j['country_iso2'],j['query_original_candidate']
        p=prevkit/'raw_downloads'/f'GT__{tid}__{g}.csv'
        if not p.is_file():continue
        files['SINGLE_CSV_FILES']+=1;sourcehash[str(p)]=sha(p)
        parsed,errors,headers_ok=parse_source(p,[(tid,q)])
        rejections.extend({'topic_id':tid,'country_iso2':g,'batch_id':'SINGLE',**x} for x in errors)
        if headers_ok and parsed[tid]:
            scope='gt_single_'+hashlib.sha256(f'{tid}|{g}|{q}|{START}|{END}'.encode()).hexdigest()[:16]
            insert(tid,g,q,parsed[tid],p,scope,j['explore_url'],'google_trends_single_export_or_pytrends','SINGLE',errors)
    first_set=set(pairs)
    for j in plan:
        geo,bid=j['market'],j['batch_id'];p=kit/'raw_batches'/geo/j['download_filename']
        if not p.is_file():continue
        files['BATCH_CSV_FILES']+=1;sourcehash[str(p)]=sha(p)
        expected=expected_by_batch[bid]
        parsed,errors,headers_ok=parse_source(p,expected)
        rejections.extend({'country_iso2':geo,'batch_id':bid,**x} for x in errors)
        if not headers_ok:continue
        scope='gt_compare_five_'+hashlib.sha256((geo+'|'+ '|'.join(q for _,q in expected)+'|'+START+'|'+END).encode()).hexdigest()[:16]
        for tid,q in expected:
            if (tid,geo,START) in first_set:
                files['SINGLE_SOURCES_PREFERRED_TO_COMPARISON']+=1
                continue
            if parsed.get(tid):
                insert(tid,geo,q,parsed[tid],p,scope,j['explore_url'],'google_trends_5term_compare_export',bid,errors)
    # Cross-source collision with historical V1 => fail closed (new topic IDs should never overlap V1).
    all_existing_ids={x['topic_id'] for x in legacy}
    if any(x['topic_id'] in all_existing_ids for x in data):raise RuntimeError('COLLISION legacy/new topic_id; release aborted')
    merged=legacy+sorted(data,key=lambda x:(x['topic_id'],x['country_iso2'],x['period_start']))
    write_csv(out/'01_HISTORIQUE_30_REFERENCE_COPIE.csv',legacy,CORE_FIELDS)
    write_csv(out/'02_OBSERVATIONS_NOUVELLES_CANDIDATES.csv',data,CORE_FIELDS)
    write_csv(out/'03_GOOGLE_TRENDS_ASSEMBLAGE_150_CANDIDAT.csv',merged,CORE_FIELDS)
    m1=[]
    for r in merged:
        if not re.fullmatch(r'\d+(?:\.\d+)?',str(r['value'])):continue
        m1.append({'ingredient':r['topic_id'],'country':r['country_iso2'],'date':r['period_start'],'source':r['source'],'metric':r['metric'],'value':r['value'],'normalization_scope':r['normalization_scope_id'],'is_synthetic':r['is_synthetic'],'source_url':r['source_url'],'qa_status':r['qa_status']})
    write_csv(out/'04_M1_LONG_CANDIDAT.csv',m1,['ingredient','country','date','source','metric','value','normalization_scope','is_synthetic','source_url','qa_status'])
    write_csv(out/'05_REJETS_A_VERIFIER.csv',rejections,sorted({k for x in rejections for k in x} or {'issue'}))
    write_csv(out/'06_COUVERTURE_ET_QA_PAR_SERIE.csv',series,['topic_id','market','batch','observations','rejections','coverage_94','quality','flags','source'])
    total_ids={r['topic_id'] for r in merged};new_ids={r['topic_id'] for r in data}
    qa={'status':'CANDIDATE_NOT_RELEASE_READY','release_ready':False,'master_v1_read_only':str(master),'v1_rows_unmodified':len(legacy),'v1_concepts_unmodified':30,
        'new_concepts_with_observations':len(new_ids),'distinct_concepts_in_assembly':len(total_ids),'target_concepts':150,
        'missing_concepts_to_target':150-len(total_ids),'new_monthly_observations':len(data),'all_monthly_observations_including_v1':len(merged),
        'new_series_coverage_count':len({(r['topic_id'],r['country_iso2']) for r in data}),'files_processed':dict(files),'rejections':len(rejections),'duplicate_rows_in_candidate_sources_ignored':dups,
        'complete_94month_series_candidates':sum(s['coverage_94'] for s in series),'cnn_min36month_series_candidates':sum(s['observations']>=36 for s in series),
        'source_files_sha256':sourcehash,'warnings':['Batch five-term comparison indices are shared within the batch and NOT comparable to single-term or other batches','Five-term comparison can suppress small signals; review ALL_ZERO flags and missing values','Existing Google historical series have different normalization windows; not recomputed here','No label generation for M2; do not retrain supervised classifier with unapproved labels','No sales measured','No new observations fabricated; provenance retained','Check rights before external/public release']}
    write_json(out/'07_BILAN_QA.json',qa)
    write_json(out/'08_MANIFEST_SHA256.json',{p.name:sha(p) for p in out.glob('*') if p.is_file()})
    print('ASSEMBLAGE TERMINE (aucune modification des sources) :',out)
    print('Concepts representes',len(total_ids),'/150; observations',len(merged),'dont nouvelles',len(data))
    print('Statut : CANDIDATE_NOT_RELEASE_READY. Lire 07_BILAN_QA.json et 06_COUVERTURE_ET_QA_PAR_SERIE.csv')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['status','assemble']);p.add_argument('--root',default='.');p.add_argument('--master')
    a=p.parse_args();a.root=Path(a.root).resolve();kit=Path(__file__).resolve().parent
    try:
        inputs=prepare_inputs(a.root,kit,a.master)
        if a.mode=='status':status(a,kit,inputs)
        else:assemble(a,kit,inputs)
    except Exception as e:
        print('ARRET DE SECURITE:',type(e).__name__,str(e),file=sys.stderr);return 2
    return 0

if __name__=='__main__':sys.exit(main())

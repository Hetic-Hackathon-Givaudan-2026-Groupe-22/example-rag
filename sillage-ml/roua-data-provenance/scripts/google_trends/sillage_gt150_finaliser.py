#!/usr/bin/env python3
"""SILLAGE GT-150 — audited, non-destructive, offline technical release.

Reads only an existing ASSEMBLAGE_... directory created by sillage_gt_150_batch_import.py.
Never collects data, guesses values, alters source files, or fabricates supervised labels.
Python 3.11+ standard library only.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, hashlib, json, math, re, shutil, sqlite3, sys
from pathlib import Path

PERIODS = [(2019 + (m // 12), 1 + (m % 12)) for m in range(94)]
EXPECTED_MONTHS = {f'{y:04d}-{mo:02d}-01' for y, mo in PERIODS}
MARKETS = ('FR', 'US', 'JP', 'KR', 'AE')
MAIN = '03_GOOGLE_TRENDS_ASSEMBLAGE_150_CANDIDAT.csv'
QA = '07_BILAN_QA.json'
COVER = '06_COUVERTURE_ET_QA_PAR_SERIE.csv'
ORIG_REJECT = '05_REJETS_A_VERIFIER.csv'
MANIFEST = '08_MANIFEST_SHA256.json'
CSV_ALL = ['topic_id','country_iso2','period_start','value','frequency','metric','source','normalization_scope_id','source_url','query_original','raw_file','raw_sha256','is_synthetic','qa_status','qa_flags','batch_id']
CSV_CLEAN = ['topic_id','country_iso2','period_start','value','normalization_scope_id','source','source_url','query_original','batch_id','is_synthetic','data_status']
CSV_M1 = ['ingredient','country','date','source','metric','value','normalization_scope','is_synthetic','source_url']
QC_FIELDS = ['topic_id','country_iso2','origin','n_rows','months_expected','nonzero_months','numeric_min','numeric_max','normalization_scope_id','batch_id','status','issues']


def csvload(path):
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def csvwrite(path, fields, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)


def sha256(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def writemeta(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


def discover(root,override):
    if override:
        p=Path(override).expanduser().resolve()
        if not p.is_dir():raise FileNotFoundError(p)
        return p
    base=root/'SILLAGE_GT_150_RUNS'
    paths=sorted((p for p in base.glob('ASSEMBLAGE_*') if (p/MAIN).is_file()),reverse=True)
    if not paths:raise FileNotFoundError('Aucun assemblage trouvé : utiliser --assembly ...')
    return paths[0]


def check_manifest(assembly, entries):
    p=assembly/MANIFEST
    if not p.is_file():raise FileNotFoundError(f'Manifeste SHA256 absent : {p}')
    manifest=json.loads(p.read_text(encoding='utf-8-sig'))
    for name in entries:
        source=assembly/name
        if not source.is_file():raise FileNotFoundError(source)
        expected=manifest.get(name)
        if not expected:raise RuntimeError(f'SHA256 absent du manifeste : {name}')
        actual=sha256(source)
        if actual.lower()!=str(expected).lower():raise RuntimeError(f'SHA256 ne correspond pas pour {name}. REFUS de continuer.')


def is_false(x):return str(x).casefold().strip() in ('false','0','non','no','')


def validate_series(rows):
    issue=set();valmap={};scope=set();batches=set();origin={}
    for row in rows:
        scope.add(row.get('normalization_scope_id',''));batches.add(row.get('batch_id',''))
        origin[row.get('batch_id','')]='legacy' if row.get('batch_id')=='LEGACY_V1' else 'new'
        date=row.get('period_start','');country=row.get('country_iso2','')
        if country not in MARKETS:issue.add('COUNTRY_INVALID')
        if date not in EXPECTED_MONTHS:issue.add('DATE_OUT_OF_WINDOW_OR_NON_MONTHLY')
        if date in valmap:issue.add('DUPLICATE_MONTH')
        if row.get('frequency')!='monthly':issue.add('FREQUENCY_NOT_MONTHLY')
        if row.get('metric')!='search_interest_index':issue.add('METRIC_UNEXPECTED')
        if not row.get('source_url','').strip():issue.add('SOURCE_URL_MISSING')
        if not row.get('query_original','').strip():issue.add('QUERY_MISSING')
        if not is_false(row.get('is_synthetic')):issue.add('SYNTHETIC_DATA')
        q=row.get('qa_status','').upper()
        if q not in ('TECHNICAL_QA_CANDIDATE','NORMALIZED_CANDIDATE'):
            issue.add('QA_ROW_REVIEW_OR_UNKNOWN')
        if row.get('qa_flags','').strip() and row.get('batch_id')!='LEGACY_V1':
            issue.add('QA_FLAGS_PRESENT')
        try:
            v=float(row.get('value',''))
            if not math.isfinite(v) or not (0<=v<=100):raise ValueError
            valmap[date]=v
        except Exception:issue.add('VALUE_MISSING_INVALID_CENSORED')
    if len(rows)!=94 or set(valmap)!=EXPECTED_MONTHS:issue.add('NOT_COMPLETE_94_MONTHS')
    if len(scope)!=1 or not next(iter(scope),''):issue.add('MIXED_OR_MISSING_NORMALIZATION_SCOPE')
    if len(batches)!=1:issue.add('MIXED_BATCH_ORIGIN')
    if valmap and not any(x>0 for x in valmap.values()):issue.add('ALL_ZERO_LOW_SIGNAL')
    if not rows:issue.add('EMPTY_SERIES')
    ordered=[v for d,v in sorted(valmap.items())]
    n_nonzero=sum(v>0 for v in ordered)
    if rows and n_nonzero<6:issue.add('VERY_SPARSE_LESS_THAN_6_NONZERO_MONTHS')
    # Sparse is a review warning, not a hard technical failure: keep the original full series
    soft={'VERY_SPARSE_LESS_THAN_6_NONZERO_MONTHS'}
    hard=issue-soft
    return {
        'status':'TECHNICAL_PASS' if not hard else 'REVIEW',
        'issues':';'.join(sorted(issue)),
        'n_rows':len(rows),'months_expected':len(set(valmap)&EXPECTED_MONTHS),
        'nonzero_months':n_nonzero,'numeric_min':min(ordered) if ordered else '',
        'numeric_max':max(ordered) if ordered else '',
        'normalization_scope_id':next(iter(scope)) if len(scope)==1 else '',
        'batch_id':next(iter(batches)) if len(batches)==1 else '',
        'origin':'legacy' if next(iter(batches),'')=='LEGACY_V1' else 'new'
    }


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--root',default='.',help='Dossier Givaudan')
    a.add_argument('--assembly',help='Dossier exact ASSEMBLAGE_... (recommandé)')
    args=a.parse_args();root=Path(args.root).expanduser().resolve();assembly=discover(root,args.assembly)
    check_manifest(assembly,[MAIN,QA,COVER])
    qa=json.loads((assembly/QA).read_text(encoding='utf-8-sig'))
    rows=csvload(assembly/MAIN)
    coverage=csvload(assembly/COVER)
    if len(rows)!=qa['all_monthly_observations_including_v1']:
        raise RuntimeError('Nombre de lignes incompatible avec 07_BILAN_QA.json')
    if len(rows)!=66889 or qa.get('distinct_concepts_in_assembly')!=150:
        raise RuntimeError('Assemblage inattendu : ce kit cible le lot réel 150 / 66 889 de décembre 2026; aucun fichier créé')
    if sum(r.get('batch_id')=='LEGACY_V1' for r in rows)!=12784:
        raise RuntimeError('Les 12 784 observations V1 ne sont pas conservées intégralement; aucun fichier créé')
    if not set(CSV_ALL).issubset(set(rows[0])):
        raise RuntimeError('Colonnes inattendues dans le fichier 03')
    if len(coverage)!=qa['new_series_coverage_count']:
        raise RuntimeError('06_COUVERTURE et 07_BILAN contradictoires')

    groups=collections.defaultdict(list)
    for r in rows:
        groups[(r['topic_id'],r['country_iso2'])].append(r)
    if len({x[0] for x in groups})!=150:raise RuntimeError('150 concepts uniques non retrouvés')
    qc=[];accepted=[];quarantine=[]
    coverdict={(r['topic_id'],r['market']):r for r in coverage}
    for (topic,geo),sr in sorted(groups.items()):
        q=validate_series(sr)
        # Require agreement with the earlier importer for new series.
        if q['origin']=='new':
            c=coverdict.get((topic,geo))
            if not c:
                q['status']='REVIEW';q['issues']+=';MISSING_COVERAGE_ROW'
            elif int(c.get('observations',-1))!=q['n_rows']:
                q['status']='REVIEW';q['issues']+=';COVERAGE_ROW_COUNT_MISMATCH'
            elif c.get('quality')!='CANDIDATE':
                q['status']='REVIEW';q['issues']+=';INITIAL_IMPORT_REVIEW'
        qrow={'topic_id':topic,'country_iso2':geo,**q}
        qc.append(qrow)
        (accepted if q['status']=='TECHNICAL_PASS' else quarantine).extend(sr)
    if len(qc)!=len(groups):raise RuntimeError('QC count mismatch')

    # Separate, new output tree; no writes to source directory.
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out=root/'SILLAGE_GT150_TECH_RELEASES'/f'GT150_TECH_{stamp}'
    out.mkdir(parents=True,exist_ok=False)
    csvdir=out/'csv';csvdir.mkdir()
    csvwrite(csvdir/'01_ALL_66889_WITH_SOURCE_QA.csv',CSV_ALL,rows)
    clean=[{'topic_id':r['topic_id'],'country_iso2':r['country_iso2'],
            'period_start':r['period_start'],'value':r['value'],
            'normalization_scope_id':r['normalization_scope_id'],'source':r['source'],
            'source_url':r['source_url'],'query_original':r['query_original'],
            'batch_id':r['batch_id'],'is_synthetic':'false','data_status':'TECHNICAL_PASS_NOT_BUSINESS_VALIDATED'}
           for r in accepted]
    clean.sort(key=lambda r:(r['topic_id'],r['country_iso2'],r['period_start']))
    csvwrite(csvdir/'02_M3_M4_SERIES_94MOIS_TECH_PASS.csv',CSV_CLEAN,clean)
    m1=[{'ingredient':r['topic_id'],'country':r['country_iso2'],'date':r['period_start'],
         'source':r['source'],'metric':'search_interest_index','value':r['value'],
         'normalization_scope':r['normalization_scope_id'],'is_synthetic':'false',
         'source_url':r['source_url']} for r in clean]
    csvwrite(csvdir/'03_M1_LONG_TECH_PASS.csv',CSV_M1,m1)
    csvwrite(csvdir/'04_SERIES_QUALITY_AUDIT.csv',QC_FIELDS,qc)
    csvwrite(csvdir/'05_ROWS_IN_REVIEW_NOT_DELETED.csv',CSV_ALL,quarantine)
    if (assembly/ORIG_REJECT).exists():
        shutil.copy2(assembly/ORIG_REJECT,csvdir/'06_ORIGINAL_REJECTED_CELLS.csv')
    # Copy provenance manifest as-is for independent source chain checking.
    shutil.copy2(assembly/MANIFEST,out/'ORIGINAL_ASSEMBLY_MANIFEST_SHA256.json')

    db=out/'sillage_gt150_tech_curated.sqlite'
    con=sqlite3.connect(db)
    try:
        con.executescript('''
          PRAGMA journal_mode=DELETE;
          CREATE TABLE observations_all (
           topic_id TEXT NOT NULL,country_iso2 TEXT NOT NULL,period_start TEXT NOT NULL,
           value TEXT,frequency TEXT,metric TEXT,source TEXT,normalization_scope_id TEXT,
           source_url TEXT,query_original TEXT,raw_file TEXT,raw_sha256 TEXT,
           is_synthetic TEXT,qa_status TEXT,qa_flags TEXT,batch_id TEXT);
          CREATE TABLE series_qa (
           topic_id TEXT NOT NULL,country_iso2 TEXT NOT NULL,origin TEXT,n_rows INTEGER,
           months_expected INTEGER,nonzero_months INTEGER,numeric_min REAL,numeric_max REAL,
           normalization_scope_id TEXT,batch_id TEXT,status TEXT,issues TEXT,
           PRIMARY KEY(topic_id,country_iso2));
          CREATE VIEW observations_model_technical_pass AS
           SELECT a.topic_id,a.country_iso2,a.period_start,CAST(a.value AS REAL) AS value,
            a.normalization_scope_id,a.source,a.source_url,a.query_original,a.batch_id
           FROM observations_all a JOIN series_qa q USING(topic_id,country_iso2)
           WHERE q.status='TECHNICAL_PASS';
          CREATE INDEX idx_all_topic_country_month ON observations_all(topic_id,country_iso2,period_start);
        ''')
        con.executemany('INSERT INTO observations_all VALUES ('+','.join('?'*len(CSV_ALL))+')',[[r.get(k,'') for k in CSV_ALL] for r in rows])
        con.executemany('INSERT INTO series_qa VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
         [[q.get(k,'') for k in QC_FIELDS] for q in qc])
        con.commit()
        integrity=con.execute('PRAGMA integrity_check').fetchone()[0]
        assert integrity=='ok',integrity
        assert con.execute('SELECT COUNT(*) FROM observations_all').fetchone()[0]==len(rows)
        assert con.execute('SELECT COUNT(*) FROM observations_model_technical_pass').fetchone()[0]==len(accepted)
    finally:con.close()
    qcounter=collections.Counter(q['status'] for q in qc)
    marketpass=collections.Counter(q['country_iso2'] for q in qc if q['status']=='TECHNICAL_PASS')
    pass_topics={q['topic_id'] for q in qc if q['status']=='TECHNICAL_PASS'}
    reasons=collections.Counter()
    for q in qc:
        if q['status']=='REVIEW':reasons.update(x for x in q['issues'].split(';') if x)
    report={
     'status':'TECHNICAL_RELEASE_CANDIDATE_NOT_BUSINESS_VALIDATED',
     'release_ready_for_business_or_publication':False,
     'technical_pass_cnn_experiment_only':True,
     'assembly_path':str(assembly),'source_assembly_sha256':sha256(assembly/MAIN),
     'input_rows_preserved':len(rows),'original_v1_rows_preserved':12784,
     'concepts_all':150,'distinct_series_all':len(qc),
     'series_technical_pass':qcounter['TECHNICAL_PASS'],
     'series_held_for_review':qcounter['REVIEW'],
     'rows_technical_pass':len(accepted),'rows_held_for_review':len(quarantine),
     'concepts_with_technical_pass':len(pass_topics),
     'passes_by_market':dict(sorted(marketpass.items())),
     'review_reasons':dict(reasons.most_common()),
     'initial_import_rejections':qa.get('rejections'),
     'initial_import_processed_files':qa.get('files_processed'),
     'warnings':['TECHNICAL_PASS only certifies format and basic time-series integrity, not semantic relevance or prospective validity.',
         'Google Trends normalizes 5-term batches jointly; do NOT compare index levels across scopes or countries.',
         'Historic 2014-2026 reference indices and new 2019-2026 batch indices must not be treated as identically scaled.',
         'Series with QA flags, nonnumerical values, missing months, or all zero are held in review, not deleted.',
         'Legacy censored 0.5 values flagged NEEDS_REVIEW are excluded from model-ready exports.',
         'Overlapping rolling CNN windows are not independent. Split by date, test on held-out concepts, preserve normalization scopes.',
         'Google Trends is an interest index, not sales, and does not provide supervised buzz/trend labels for M2.',
         'Recheck source rights before sharing data externally.']
    }
    writemeta(out/'07_TECHNICAL_QA_REPORT.json',report)
    manifest={'assembly':{'path':str(assembly),'sha256':sha256(assembly/MAIN)},
              'outputs':{p.relative_to(out).as_posix():sha256(p) for p in sorted(out.rglob('*')) if p.is_file() and p.name!='08_RELEASE_SHA256.json'}}
    writemeta(out/'08_RELEASE_SHA256.json',manifest)
    print('FINALISATION TECHNIQUE TERMINEE (SOURCE INTACTE) :',out)
    print('Concepts catalogues : 150 | concepts avec au moins une serie admissible :',len(pass_topics))
    print('Series :',len(qc),'au total |',qcounter['TECHNICAL_PASS'],'admissibles pour test CNN |',qcounter['REVIEW'],'a revoir')
    print('Observations :',len(rows),'conservees |',len(accepted),'pour entrainement exploratoire |',len(quarantine),'en revue')
    print('SQLite :',db,'| integrity_check=ok')
    print('ATTENTION : TECHNICAL_PASS != validation scientifique ou metier. M2 n a aucun nouveau label.')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('REFUS DE CREER UNE RELEASE INVALIDE :',type(exc).__name__,str(exc),file=sys.stderr)
        sys.exit(1)

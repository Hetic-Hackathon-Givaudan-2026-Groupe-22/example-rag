#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE × Givaudan — ONE versioned SQLite: master + Japan V2 + entire OFF official dump.

Inputs never modified. No Git, no training, no country-of-origin imputation.
Requires Python 3.12 stdlib only. Full dump processing occurs on user's machine.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, gzip, hashlib, json, re, shutil, sqlite3, sys, unicodedata, uuid
from pathlib import Path

VERSION='SILLAGE_GLOBAL_FULL_OFF_V3_2026_11_30'
MARKETS={'en:france':'FR','en:united-states':'US','en:united-states-of-america':'US','en:japan':'JP','en:south-korea':'KR','en:republic-of-korea':'KR','en:united-arab-emirates':'AE'}
REJECT_TAGS={'en:undefined','en:null','en:unknown','en:ingredients','en:ingredient','en:other','en:none'}
# Context matters: a flavor advertised in a product name is a signal, not proof of natural ingredient.
CUE=re.compile(r'(?i)\b(?:flavou?red|flavou?r|taste|tasting|aroma|arome|arôme|saveur|goût|gout|parfum|sabor|geschmack)\b|味|風味')
DISCOVER_CUE=re.compile(r'(?i)\b(?:flavou?red|flavou?r|aroma|arome|arôme|saveur|gout|goût|sabor|taste(?:d)?)\s*(?:de|of|à|au|aux|with|:|-)?\s*([\w\- ]{3,45})')
FIELDS=('product_name','ingredients_text','ingredients_tags','categories_tags')
FIELD_REL={'product_name':'PRODUCT_NAME_MENTION','ingredients_text':'INGREDIENT_TEXT_MENTION','ingredients_tags':'INGREDIENT_TAXONOMY_MENTION','categories_tags':'PRODUCT_CATEGORY_MENTION'}

def now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
def norm(s):
    s=unicodedata.normalize('NFKC',str(s or '')).casefold()
    s=unicodedata.normalize('NFKD',s)
    return ''.join(c for c in s if unicodedata.category(c)!='Mn')
def checksum(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk)
    return h.hexdigest()
def safe_date(s):
    s=str(s or '').strip()
    if re.match(r'^\d{4}-\d{2}-\d{2}',s):return s[:10]
    if s.isdigit():
        try:return dt.datetime.fromtimestamp(int(s),dt.timezone.utc).date().isoformat()
        except (ValueError,OSError,OverflowError):pass
    return ''
def get_date(r,stem):return safe_date(r.get(stem+'_datetime')) or safe_date(r.get(stem+'_t'))
def find_master(root):
    roots=sorted((root/'SILLAGE_DATA_MASTER_V1'/'04_master').glob('build_*/sillage_data_master.sqlite'),reverse=True)
    roots=[x for x in roots if x.is_file()]
    fallback=root/'SILLAGE_GLOBAL_V3_SUPPORT'/'master_base_reference.sqlite'
    if roots:return roots[0]
    if fallback.is_file():return fallback
    raise FileNotFoundError('Missing master sqlite. Expected SILLAGE_DATA_MASTER_V1/04_master/build_*/sillage_data_master.sqlite')
def find_japan(root):
    candidates=[root/'SILLAGE_JAPAN_FLAVOR_EVIDENCE_V2'/'sillage_japan_flavor_evidence_v2.sqlite',root/'SILLAGE_GLOBAL_V3_SUPPORT'/'japan_flavors_v2_reference.sqlite']
    candidates += list(root.glob('**/sillage_japan_flavor_evidence_v2.sqlite'))[:5]
    for p in candidates:
        if p.is_file():return p
    raise FileNotFoundError('Missing Japanese Flavor V2 database. Use bundled SILLAGE_GLOBAL_V3_SUPPORT.')
def find_dump(root):
    candidates=[root/'SILLAGE_OFF_BULK_V2'/'bulk_off_input'/'en.openfoodfacts.org.products.csv.gz',root/'SILLAGE_OFF_BULK_V2'/'bulk_off_input'/'en.openfoodfacts.org.products.csv',root/'bulk_off_input'/'en.openfoodfacts.org.products.csv.gz',root/'bulk_off_input'/'en.openfoodfacts.org.products.csv',root/'SILLAGE_OFF_BULK_V2'/'en.openfoodfacts.org.products.csv.gz']
    for p in candidates:
        if p.is_file():return p
    raise FileNotFoundError('OFF complete original export not found. Expected SILLAGE_OFF_BULK_V2/bulk_off_input/en.openfoodfacts.org.products.csv.gz. Pass --dump EXACT_PATH if different.')
def sources(args,root):
    master=Path(args.master).resolve() if args.master else find_master(root)
    japan=Path(args.japan).resolve() if args.japan else find_japan(root)
    dump=Path(args.dump).resolve() if args.dump else find_dump(root)
    lexicon=Path(__file__).with_name('off_flavor_lexicon_global_v3.json')
    for p in (master,japan,dump,lexicon):
        if not p.is_file():raise FileNotFoundError(str(p))
    return master,japan,dump,lexicon

def add_catalog(conn, lexicon):
    conn.executescript('''
    CREATE TABLE g_flavor_concepts(concept_id TEXT PRIMARY KEY,canonical_name TEXT,concept_type TEXT,source_vocab TEXT,approval_status TEXT);
    CREATE TABLE g_flavor_aliases(concept_id TEXT NOT NULL,alias TEXT NOT NULL,normalized_alias TEXT NOT NULL, PRIMARY KEY(concept_id,normalized_alias));
    CREATE TABLE g_gt_crosswalk_review(topic_id TEXT PRIMARY KEY,concept_id TEXT,match_rule TEXT,approval_status TEXT);
    ''')
    raw=json.loads(lexicon.read_text(encoding='utf-8'))['concepts']
    for x in raw:
        cid=x['concept_id']
        conn.execute('INSERT OR IGNORE INTO g_flavor_concepts VALUES (?,?,?,?,?)',(cid,x['canonical_name'],x.get('concept_type','FOOD_OR_FLAVOR'),x.get('origin','OFF_V2_LEXICON'),'LEXICAL_CANDIDATE_UNVERIFIED'))
        for a in set([x['canonical_name'].lower().replace('_',' ')]+x.get('aliases',[])):
            na=norm(a).strip()
            if len(na)<2:continue
            conn.execute('INSERT OR IGNORE INTO g_flavor_aliases VALUES (?,?,?)',(cid,a,na))
    for cid,name,typ,origin,approved,status in conn.execute('SELECT flavor_id,canonical_name,concept_type,origin_rule,is_approved,review_status FROM jp_flavor_concepts_v2'):
        conn.execute('INSERT OR IGNORE INTO g_flavor_concepts VALUES (?,?,?,?,?)',(cid,name,typ,'JAPAN_V2_'+str(origin),'LEXICAL_CANDIDATE_UNVERIFIED'))
    for cid,alias,normalized,origin in conn.execute('SELECT flavor_id,alias_ja,normalized_alias,alias_source FROM jp_flavor_aliases_v2'):
        na=norm(alias).strip()
        if len(na)>=2:conn.execute('INSERT OR IGNORE INTO g_flavor_aliases VALUES (?,?,?)',(cid,alias,na))
    # Link only exact slug identity as proposed correspondence; user approval needed.
    if 'google_trends' in {x[0] for x in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
        topics=[x[0] for x in conn.execute("SELECT DISTINCT topic_id FROM google_trends WHERE topic_id IS NOT NULL")]
        for t in topics:
            cid='FLV_'+re.sub('[^A-Z0-9_]','_',t.upper())
            present=bool(conn.execute('SELECT 1 FROM g_flavor_concepts WHERE concept_id=?',(cid,)).fetchone())
            conn.execute('INSERT OR IGNORE INTO g_gt_crosswalk_review VALUES (?,?,?,?)',(t,cid if present else None,'EXACT_SLUG' if present else 'NO_EXACT_MATCH','PROPOSED_NOT_APPROVED'))
    return len(raw)

def matchers(conn):
    amap=collections.defaultdict(set)
    for cid,alias in conn.execute('SELECT concept_id,normalized_alias FROM g_flavor_aliases'):
        a=alias.strip()
        if len(a)<2:continue
        if re.search('[a-z]',a) and len(a)<3:continue
        amap[a].add(cid)
    cjk=[a for a in amap if re.search('[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]',a)]
    lat=[a for a in amap if a not in cjk]
    lat=sorted(lat,key=lambda s:(-len(s),s));cjk=sorted(cjk,key=lambda s:(-len(s),s))
    lp=re.compile(r'(?<![\w])(?:'+'|'.join(map(re.escape,lat))+r')(?![\w])') if lat else None
    cp=re.compile('|'.join(map(re.escape,cjk))) if cjk else None
    return amap,lp,cp

def table_copy(conn,japan):
    conn.execute('ATTACH DATABASE ? AS source_japan',(str(japan),))
    srcs=[t[0] for t in conn.execute("SELECT name FROM source_japan.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for name in srcs:
        dest='jp_'+name
        q=lambda v:'"'+v.replace('"','""')+'"'
        conn.execute(f'CREATE TABLE {q(dest)} AS SELECT * FROM source_japan.{q(name)}')
    conn.commit();conn.execute('DETACH DATABASE source_japan')
    for t,c in [('jp_flavor_product_links_v2','flavor_id'),('jp_flavor_monthly_activity_v2','flavor_id'),('jp_flavor_mentions_v2','flavor_id')]:
        try:conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{t}_{c} ON {t}({c})')
        except sqlite3.OperationalError:pass
    return srcs

def setup_off(conn):
    conn.executescript('''
    CREATE TABLE g_off_products(
        row_id INTEGER PRIMARY KEY,barcode TEXT,product_name TEXT,brands TEXT,
        ingredients_text TEXT,ingredients_tags TEXT,categories_tags TEXT,countries_tags TEXT,
        created_off_record TEXT,modified_off_record TEXT,source_url TEXT,source_file_row INTEGER,
        barcode_valid INTEGER NOT NULL);
    CREATE INDEX idx_g_off_barcode ON g_off_products(barcode);
    CREATE TABLE g_off_market_claims(row_id INTEGER,country_iso2 TEXT,geo_basis TEXT,
        PRIMARY KEY(row_id,country_iso2));
    CREATE INDEX idx_g_off_market ON g_off_market_claims(country_iso2,row_id);
    CREATE TABLE g_off_flavor_mentions(row_id INTEGER,concept_id TEXT,source_field TEXT,
        matched_alias TEXT,relation_type TEXT,evidence_excerpt TEXT,review_status TEXT,
        PRIMARY KEY(row_id,concept_id,source_field));
    CREATE INDEX idx_g_off_mentions_concept ON g_off_flavor_mentions(concept_id,row_id);
    CREATE TABLE g_off_product_flavors(row_id INTEGER,concept_id TEXT,matched_fields TEXT,
        best_relation_type TEXT,review_status TEXT,PRIMARY KEY(row_id,concept_id));
    CREATE INDEX idx_g_off_product_flavors_concept ON g_off_product_flavors(concept_id,row_id);
    CREATE TABLE g_off_flavor_pairs(row_id INTEGER,concept_id_a TEXT,concept_id_b TEXT,
        relationship TEXT,review_status TEXT,PRIMARY KEY(row_id,concept_id_a,concept_id_b));
    CREATE INDEX idx_g_off_pairs_a ON g_off_flavor_pairs(concept_id_a,concept_id_b);
    CREATE TABLE g_off_tag_links(row_id INTEGER, tag TEXT, PRIMARY KEY(row_id,tag)) WITHOUT ROWID;
    CREATE INDEX idx_g_off_tag_links_tag ON g_off_tag_links(tag,row_id);
    CREATE TABLE g_off_tag_discovery(tag TEXT PRIMARY KEY,product_count INTEGER NOT NULL,
        example_barcode TEXT,discovery_status TEXT NOT NULL);
    CREATE TABLE g_off_phrase_discovery(phrase_norm TEXT PRIMARY KEY,
        product_count INTEGER NOT NULL,example_product TEXT,discovery_status TEXT NOT NULL);
    CREATE TABLE g_run_provenance(key TEXT PRIMARY KEY,value TEXT);
    CREATE TABLE g_off_monthly_record_events(concept_id TEXT,country_iso2 TEXT,period_start TEXT,
        record_count INTEGER,geo_basis TEXT,date_basis TEXT,point_in_time_validated INTEGER,
        PRIMARY KEY(concept_id,country_iso2,period_start));
    ''')

def extract_mentions(r,amap,lp,cp):
    byconcept=collections.defaultdict(list); field_spans=collections.defaultdict(list)
    for field in FIELDS:
        original=r.get(field) or ''
        value=norm(original)
        if field.endswith('_tags'):
            # Taxonomy names stay source-field-specific: never infer ingredient from category.
            value=' | '.join(token.split(':',1)[-1].replace('-',' ').replace('_',' ') for token in value.split(','))
        if not value:continue
        found=set()
        for pat in (lp,cp):
            if pat is None:continue
            for m in pat.finditer(value):
                alias=m.group(0)
                for cid in amap.get(alias,()):
                    if cid in found:continue
                    found.add(cid)
                    s=max(0,m.start()-40);e=min(len(value),m.end()+40)
                    cue=field in ('product_name','ingredients_text') and bool(CUE.search(value[max(0,m.start()-25):min(len(value),m.end()+25)]))
                    relation='FLAVOR_CLAIM_TEXT' if cue else FIELD_REL[field]
                    byconcept[cid].append((field,alias,relation,value[s:e]))
                    field_spans[field].append((cid,m.start(),m.end()))
    return byconcept,field_spans

def make_views(conn):
    conn.executescript('''
    CREATE VIEW v_g_off_discovered_ingredient_evidence AS
      SELECT ('OFFTAG::' || l.tag) AS candidate_concept_id,l.tag AS ingredient_taxonomy_tag,
             l.row_id,p.barcode,p.product_name,p.created_off_record,p.source_url,
             'INGREDIENT_TAXONOMY_CANDIDATE_NOT_VERIFIED' AS relation_type
      FROM g_off_tag_links l JOIN g_off_products p ON p.row_id=l.row_id;
    CREATE VIEW v_g_off_taxonomy_country_presence AS
      SELECT ('OFFTAG::' || l.tag) AS candidate_concept_id,m.country_iso2,m.geo_basis,
             p.barcode AS source_record_id,p.created_off_record AS record_date,
             'INGREDIENT_TAXONOMY_CANDIDATE_NOT_VALIDATED' AS evidence_relation
      FROM g_off_tag_links l JOIN g_off_market_claims m ON m.row_id=l.row_id
           JOIN g_off_products p ON p.row_id=l.row_id;
    CREATE VIEW v_g_m3_off_taxonomy_record_events AS
      SELECT ('OFFTAG::' || l.tag) AS candidate_concept_id,m.country_iso2,
             SUBSTR(p.created_off_record,1,7)||'-01' AS month_start,
             COUNT(*) AS off_record_created_mentions,
             'OFF_RECORD_CREATED_NOT_PRODUCT_LAUNCH' AS date_semantics,
             0 AS point_in_time_validated
      FROM g_off_tag_links l JOIN g_off_market_claims m ON m.row_id=l.row_id
           JOIN g_off_products p ON p.row_id=l.row_id
      WHERE LENGTH(p.created_off_record)>=10
      GROUP BY l.tag,m.country_iso2,SUBSTR(p.created_off_record,1,7);
    CREATE VIEW v_g_m2_off_market_features AS
      SELECT f.concept_id,m.country_iso2,COUNT(DISTINCT f.row_id) AS distinct_source_rows,
             COUNT(DISTINCT p.barcode) AS distinct_barcodes,
             COUNT(DISTINCT p.brands) AS distinct_brand_strings,
             MIN(p.created_off_record) AS first_off_record_created,
             MAX(p.created_off_record) AS last_off_record_created,
             0 AS buzz_trend_labels_validated
      FROM g_off_product_flavors f JOIN g_off_products p ON p.row_id=f.row_id
           JOIN g_off_market_claims m ON m.row_id=f.row_id
      GROUP BY f.concept_id,m.country_iso2;
    CREATE VIEW v_g_off_product_flavors AS
      SELECT f.concept_id,c.canonical_name,p.row_id,p.barcode,p.product_name,p.ingredients_text,
             f.matched_fields,f.best_relation_type,p.created_off_record,p.source_url,
             f.review_status
      FROM g_off_product_flavors f JOIN g_off_products p ON p.row_id=f.row_id
      JOIN g_flavor_concepts c ON c.concept_id=f.concept_id;
    CREATE VIEW v_g_japan_flavor_evidence AS
      SELECT flavor_id AS concept_id,source AS source_family,source_record_id,
             country_iso2,geo_basis,evidence_date,date_type,product_name_ja AS product_name,
             best_relation_type AS evidence_relation,approval_status AS review_status,source_url
      FROM jp_flavor_product_links_v2;
    CREATE VIEW v_g_country_presence AS
      SELECT f.concept_id,m.country_iso2,m.geo_basis,'OPEN_FOOD_FACTS' AS source_family,
             'OFF_PRODUCT_RECORD' AS date_type,p.created_off_record AS record_date,
             p.barcode AS source_record_id, f.best_relation_type AS evidence_relation,
             'CANDIDATE' AS review_status
      FROM g_off_product_flavors f JOIN g_off_market_claims m ON m.row_id=f.row_id
           JOIN g_off_products p ON p.row_id=f.row_id
      UNION ALL
      SELECT flavor_id,country_iso2,geo_basis,source,
             date_type,evidence_date,source_record_id,best_relation_type,approval_status
      FROM jp_flavor_product_links_v2;
    CREATE VIEW v_g_m3_source_signals AS
      SELECT flavor_id AS concept_id,country_iso2,'CAA_DECLARATIONS' AS signal_source,
             month_start AS period_start,notification_mentions AS metric_value,
             'REGULATORY_NOTIFICATION_MENTIONS' AS metric_name,
             point_in_time_validated FROM jp_flavor_monthly_activity_v2
      UNION ALL
      SELECT concept_id,country_iso2,'OFF' AS signal_source,period_start,record_count,
             'OFF_RECORD_CREATIONS_NOT_PRODUCT_LAUNCHES' AS metric_name,
             point_in_time_validated FROM g_off_monthly_record_events;
    CREATE VIEW v_g_m4_evidence_counts AS
      SELECT concept_id,country_iso2,geo_basis,source_family,COUNT(*) AS evidence_count,
             MIN(record_date) AS first_record_date,MAX(record_date) AS last_record_date
      FROM v_g_country_presence GROUP BY concept_id,country_iso2,geo_basis,source_family;
    CREATE VIEW v_g_m5_off_documents AS
      SELECT p.row_id AS document_id,p.source_url,'OPEN_FOOD_FACTS' AS source_family,
             p.product_name,p.ingredients_text,p.categories_tags,p.ingredients_tags,
             p.created_off_record,'ODbL_REVIEW_REQUIRED' AS rights_status
      FROM g_off_products p;
    CREATE VIEW v_g_google_trends_candidate_join AS
      SELECT t.*,w.concept_id AS flavor_concept_suggestion,w.approval_status AS crosswalk_status
      FROM google_trends t LEFT JOIN g_gt_crosswalk_review w ON w.topic_id=t.topic_id;
    ''')


def execute(args):
    root=Path(args.project_root).resolve();master,japan,dump,lexicon=sources(args,root)
    print('MASTER:',master,flush=True)
    print('JAPON V2:',japan,flush=True)
    print('OFF COMPLET:',dump,flush=True)
    if not args.smoke_max_rows and 'off_product_candidates' in dump.name.lower():
        raise SystemExit('STOP: selected pilot file, not full OFF dump. Provide full original en.openfoodfacts.org.products.csv.gz')
    # Scan is designed to retain all rows. A large output can use many GB; never overwrite old data.
    free=shutil.disk_usage(root).free
    if not args.smoke_max_rows and free<6*1024**3:
        raise SystemExit(f'Insufficient free space for full OFF SQLite: {free/1024**3:.1f} GiB. Need at least 6 GiB, preferably 15 GiB. Existing sources untouched.')
    targetroot=Path(args.output_root).resolve() if args.output_root else root/'SILLAGE_DATA_MASTER_V1'/'04_master'/'global_v3'
    targetroot.mkdir(parents=True,exist_ok=True)
    run=targetroot / (('SMOKE_' if args.smoke_max_rows else 'FULL_')+now()+'_'+uuid.uuid4().hex[:6])
    run.mkdir(exist_ok=False)
    dst=run/'sillage_global_evidence_v3.sqlite'
    conn=sqlite3.connect(dst)
    conn.execute('PRAGMA foreign_keys=OFF')
    conn.execute('PRAGMA journal_mode=DELETE')
    conn.execute('PRAGMA synchronous=NORMAL')
    conn.execute('PRAGMA temp_store=MEMORY')
    conn.execute('PRAGMA cache_size=-64000')
    try:
        src=sqlite3.connect(f'file:{master.as_posix()}?mode=ro',uri=True)
        src.backup(conn);src.close()
        print('BASE GLOBALE V1 REPRISE',flush=True)
        copied=table_copy(conn,japan)
        print('TABLES JAPONAISES V2 COPIÉES:',len(copied),flush=True)
        nlex=add_catalog(conn,lexicon)
        amap,lp,cp=matchers(conn)
        setup_off(conn)
        conn.commit()
        source_sha=checksum(dump)
        print('OFF SHA-256:',source_sha,flush=True)
        count=0; validcodes=0; concepts_hit=0; mentions=0;pairs=0;bad_codes=0;dates=0;tag_links=0
        market_count=collections.Counter(); monthly=collections.Counter()
        tags=collections.Counter();tag_samples={};phrases=collections.Counter();phrase_samples={}
        # IMPORTANT: UTF8 with replacement is recorded. Source file itself is untouched.
        opener=gzip.open if dump.suffix.lower()=='.gz' else open
        with opener(dump,'rt',encoding='utf-8-sig',errors='replace',newline='') as f:
            reader=csv.DictReader(f,delimiter='\t')
            if not reader.fieldnames or not {'code','product_name'}.issubset(reader.fieldnames):
                raise RuntimeError('Not a standard OFF tab-separated export. Required fields code,product_name missing: '+str(reader.fieldnames[:15] if reader.fieldnames else None))
            for r in reader:
                count+=1
                if args.smoke_max_rows and count>args.smoke_max_rows:
                    count-=1;break
                code=(r.get('code') or '').strip()
                valid=bool(code and code.isdigit());validcodes+=int(valid);bad_codes+=int(not valid)
                name=r.get('product_name') or ''
                created=get_date(r,'created');modified=get_date(r,'last_modified')
                if created:dates+=1
                rawcountries=r.get('countries_tags') or ''
                markets=sorted({MARKETS[token.strip().lower()] for token in rawcountries.split(',') if token.strip().lower() in MARKETS})
                # Store every row, even if no known flavor and even if barcode missing.
                conn.execute('INSERT INTO g_off_products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',(
                    count,code,name,r.get('brands') or '',r.get('ingredients_text') or '',r.get('ingredients_tags') or '',
                    r.get('categories_tags') or '',rawcountries,created,modified,
                    'https://world.openfoodfacts.org/product/'+code if valid else '',count,int(valid)))
                for market in markets:
                    market_count[market]+=1
                    conn.execute('INSERT INTO g_off_market_claims VALUES (?,?,?)',(count,market,'OFF_DECLARED_COUNTRY_NOT_VERIFIED_SALES'))
                # Product-specific taxonomy discoveries are not automatically approved flavors.
                for tag in set(x.strip().casefold() for x in (r.get('ingredients_tags') or '').split(',')):
                    if tag and tag not in REJECT_TAGS and len(tag)>3:
                        tags[tag]+=1;tag_links+=1
                        conn.execute('INSERT INTO g_off_tag_links VALUES (?,?)',(count,tag))
                        if tag not in tag_samples:tag_samples[tag]=code
                for m in DISCOVER_CUE.finditer(name):
                    phrase=norm(m.group(1)).strip(' :-,./')
                    phrase=' '.join(phrase.split()[:6])
                    if phrase and len(phrase)>=3:
                        phrases[phrase]+=1
                        if phrase not in phrase_samples:phrase_samples[phrase]=name[:240]
                b,field_spans=extract_mentions(r,amap,lp,cp)
                if b:concepts_hit+=1
                for cid,hitlist in b.items():
                    fields=[]
                    best_rel='PRODUCT_CATEGORY_MENTION'
                    priority={'FLAVOR_CLAIM_TEXT':0,'PRODUCT_NAME_MENTION':1,'INGREDIENT_TEXT_MENTION':2,'INGREDIENT_TAXONOMY_MENTION':3,'PRODUCT_CATEGORY_MENTION':4}
                    for field,alias,rel,excerpt in hitlist:
                        fields.append(field)
                        if priority[rel]<priority[best_rel]:best_rel=rel
                        conn.execute('INSERT OR IGNORE INTO g_off_flavor_mentions VALUES (?,?,?,?,?,?,?)',
                                     (count,cid,field,alias,rel,excerpt,'LEXICAL_CANDIDATE_NOT_GROUND_TRUTH'))
                        mentions+=1
                    conn.execute('INSERT INTO g_off_product_flavors VALUES (?,?,?,?,?)',
                                 (count,cid,'|'.join(sorted(set(fields))),best_rel,'CANDIDATE_NOT_APPROVED'))
                    if created:
                        for market in markets:
                            monthly[(cid,market,created[:7]+'-01')]+=1
                # Associations include NAME + INGREDIENT: the Givaudan priority.
                # Do not pair nested aliases in a name as independent flavors.
                byfield={field:collections.defaultdict(list) for field in FIELDS}
                for field,spans in field_spans.items():
                    for cid,start,end in spans:byfield[field][cid].append((start,end))
                cids=sorted(b)
                for i,ca in enumerate(cids):
                    for cb in cids[i+1:]:
                        a_name=byfield['product_name'].get(ca,[])
                        b_name=byfield['product_name'].get(cb,[])
                        distinct_in_name=bool(a_name and b_name and any(ea<=sb or eb<=sa for sa,ea in a_name for sb,eb in b_name))
                        a_ing=bool(byfield['ingredients_text'].get(ca) or byfield['ingredients_tags'].get(ca))
                        b_ing=bool(byfield['ingredients_text'].get(cb) or byfield['ingredients_tags'].get(cb))
                        if distinct_in_name:
                            relation='TWO_DISTINCT_CONCEPT_MENTIONS_IN_PRODUCT_NAME'
                        elif (a_name and b_ing) or (b_name and a_ing):
                            relation='PRODUCT_NAME_AND_INGREDIENT_CO_MENTION'
                        elif a_ing and b_ing:
                            relation='TWO_INGREDIENT_CONCEPT_CO_MENTIONS'
                        else:
                            continue
                        conn.execute('INSERT OR IGNORE INTO g_off_flavor_pairs VALUES (?,?,?,?,?)',
                                     (count,ca,cb,relation,'ASSOCIATION_CANDIDATE_NOT_VALIDATED'))
                        pairs+=1
                if count%25000==0:
                    conn.commit()
                if count%250000==0:
                    print(f'OFF processed: {count:,} rows | products with known flavors {concepts_hit:,} | taxonomy candidates {len(tags):,}',flush=True)
        print('Import finished, aggregating discovery candidates...',flush=True)
        conn.executemany('INSERT INTO g_off_tag_discovery VALUES (?,?,?,?)',
                         [(t,n,tag_samples.get(t,''),'TAXONOMY_INGREDIENT_TAG_CANDIDATE_NOT_APPROVED') for t,n in tags.items()])
        conn.executemany('INSERT INTO g_off_phrase_discovery VALUES (?,?,?,?)',
                         [(t,n,phrase_samples.get(t,''),'PRODUCT_NAME_FLAVOR_CUE_CANDIDATE_NOT_APPROVED') for t,n in phrases.items()])
        conn.executemany('INSERT INTO g_off_monthly_record_events VALUES (?,?,?,?,?,?,?)',
                         [(cid,country,period,n,'OFF_DECLARED_COUNTRY','OFF_RECORD_CREATION_NOT_PRODUCT_LAUNCH',0) for (cid,country,period),n in monthly.items()])
        conn.executemany('INSERT INTO g_run_provenance VALUES (?,?)',[
            ('version',VERSION),('source_master',str(master)),('source_master_sha256',checksum(master)),
            ('source_japan',str(japan)),('source_japan_sha256',checksum(japan)),
            ('off_full_export',str(dump)),('off_dump_sha256',source_sha),('off_license','ODbL; obligations à vérifier'),
            ('off_snapshot_type','CURRENT_CATALOGUE_SNAPSHOT_NOT_HISTORICAL_SALES'),
            ('off_rows_scanned',str(count)),('scan_is_complete',str(not bool(args.smoke_max_rows))),
            ('country_semantics','OFF declared countries; CAA regulatory JP; MEXT Japanese national reference'),
            ('no_training','true'),('no_git','true'),('original_files_modified','false')])
        make_views(conn)
        conn.commit()
        integrity=conn.execute('PRAGMA integrity_check').fetchone()[0]
        if integrity!='ok':raise RuntimeError('SQLite integrity check FAILED: '+integrity)
        gt=conn.execute('SELECT COUNT(*) FROM google_trends').fetchone()[0]
        jp=conn.execute('SELECT COUNT(*) FROM jp_caa_filings').fetchone()[0]
        mext=conn.execute('SELECT COUNT(*) FROM jp_mext_foods').fetchone()[0]
        nt=conn.execute('SELECT COUNT(*) FROM g_flavor_concepts').fetchone()[0]
        report={
            'version':VERSION,'status':'SMOKE_NOT_FULL' if args.smoke_max_rows else 'FULL_OFF_DUMP_SCANNED_UNVALIDATED_LEXICAL_CANDIDATES',
            'sqlite_integrity':integrity,'output':str(dst),'source_master':str(master),'source_japan_v2':str(japan),
            'source_off_dump':str(dump),'source_off_sha256':source_sha,
            'off_rows_scanned':count,'off_valid_barcodes_rows':validcodes,'off_invalid_code_rows_retained':bad_codes,
            'off_rows_with_created_record_date':dates,'off_products_with_lexicon_hits':concepts_hit,
            'off_flavor_mention_insert_attempts':mentions,'off_candidate_association_insert_attempts':pairs,
            'off_ingredient_tag_vocab_size':len(tags),'off_ingredient_tag_product_links':tag_links,'off_name_flavor_discovery_phrase_count':len(phrases),
            'off_declared_market_rows_by_market':dict(market_count),'off_monthly_record_aggregate_rows':len(monthly),
            'global_candidate_flavor_concepts':nt,'google_trends_rows_retained':gt,
            'japan_caa_filings_retained':jp,'japan_mext_references_retained':mext,
            'japan_v2_copied_tables':len(copied),'original_inputs_unchanged':True,
            'warnings':['OFF ingredient taxonomy discovery includes generic/ambiguous tokens and must be curated.',
                        'Name mentions, aroma claims and ingredient tags are different relation types; no labeling as ground truth.',
                        'OFF record creation is NOT product launch or true historical sales.',
                        'Country is evidence jurisdiction or OFF declared country, not food origin.',
                        'CAA notification is not product launch. JP point-in-time validity requires source history.',
                        'Legacy V4 concept mappings unapproved. Wikimedia is language scoped, not country.',
                        'Check ODbL and source rights before combination with proprietary data.',
                        'No training, no model labels generated.']}
        (run/'BILAN_QA_GLOBAL_V3.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        with (run/'CATALOGUE_CONCEPTS_CANDIDATS.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['concept_id','canonical_name','concept_type','source_vocab','approval_status'])
            w.writerows(conn.execute('SELECT * FROM g_flavor_concepts ORDER BY concept_id'))
        with (run/'DECOUVERTE_INGREDIENTS_OFF.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['tag_off','products_mentioning_tag','example_barcode','status'])
            w.writerows(conn.execute('SELECT * FROM g_off_tag_discovery ORDER BY product_count DESC'))
        with (run/'CROSSWALK_GOOGLE_REVIEW.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['topic_id','proposed_concept_id','matching_rule','approval_status'])
            w.writerows(conn.execute('SELECT * FROM g_gt_crosswalk_review ORDER BY topic_id'))
        (run/'README_IMPORTANT.md').write_text(
            '# SILLAGE V3: base unique Google Trends + Japon + Open Food Facts\n\n'
            'Base: `sillage_global_evidence_v3.sqlite`. Toutes les tables précédentes de V1 sont conservées; '
            'les tables japonaises V2 sont préfixées `jp_`; les nouvelles OFF sont préfixées `g_off_`.\n\n'
            'Regarder `v_g_country_presence`, `v_g_japan_flavor_evidence`, `v_g_off_product_flavors`, `v_g_off_discovered_ingredient_evidence`, '
            '`v_g_m3_source_signals`, `v_g_m3_off_taxonomy_record_events`, `v_g_m2_off_market_features`, `v_g_off_taxonomy_country_presence`, `v_g_m4_evidence_counts`, `v_g_m5_off_documents`, '
            '`v_g_google_trends_candidate_join`.\n\n'
            'À ce stade, le lexique relie automatiquement les saveurs reconnues (y compris goût/arôme) aux produits; '
            'TOUS les tags ingrédients rencontrés sont disponibles pour l’élargissement non plafonné du catalogue '
            'dans `g_off_tag_discovery`. Ces tags ne sont pas tous des saveurs validées.\n\n'
            'Ne pas confondre produits, composants, concepts, associations et événements. '
            'La source OFF est un snapshot, ses dates de création sont celles des fiches. '
            'Le Japon CAA est un signal réglementaire daté; MEXT est un référentiel nutritionnel. '
            'La source initiale et les bases V1/V2 ne sont pas modifiées. '
            'V3 n’entraîne aucun modèle et ne fabrique aucun label buzz/trend.\n',encoding='utf-8')
        if not args.smoke_max_rows:(run/'.COMPLETED_FULL').write_text('FULL_EXPORT_SCANNED; QA PASS; MODEL_LABELS_NOT_VALIDATED\n',encoding='utf-8')
        print('\n=== SILLAGE GLOBAL V3 ===',flush=True)
        print('OFF ROWS:',count,'| known-flavor rows:',concepts_hit,'| ingredient tags:',len(tags),'| taxonomy links:',tag_links,flush=True)
        print('JAPAN CAA:',jp,'| MEXT:',mext,'| GT:',gt,'| SQLite:',integrity,flush=True)
        print('OUTPUT:',dst,flush=True)
        print('QA:',run/'BILAN_QA_GLOBAL_V3.json',flush=True)
        if args.smoke_max_rows:print('SMOKE ONLY — NOT FULL OFF DATABASE',flush=True)
        else: print('OFF FULL SCAN COMPLETE — SOURCES UNCHANGED — NO GIT — NO TRAINING',flush=True)
        return report
    finally:conn.close()

if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Construct ONE versioned SILLAGE database with full OFF dump + Japan V2 + GT')
    ap.add_argument('--project-root',default='.',help='C:/Users/chadh/Projects/Givaudan')
    ap.add_argument('--master',default='')
    ap.add_argument('--japan',default='')
    ap.add_argument('--dump',default='')
    ap.add_argument('--output-root',default='')
    ap.add_argument('--smoke-max-rows',type=int,default=0,help='Only for reproducible tests, NOT a final build')
    try: execute(ap.parse_args())
    except Exception as e:
        print('ERROR: ',type(e).__name__,str(e),file=sys.stderr)
        sys.exit(1)

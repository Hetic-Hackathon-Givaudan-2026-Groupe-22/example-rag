#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE × Givaudan | OFF Flavor & Food Evidence V2.

Construct a NEW, standalone OFF evidence database and M1-M5 exports from the
user's already filtered OFF pilot20 sample. All claims are lexical candidates.
NO model training. NO country inference. NO launch/sales inference. NO edits to
existing files. Standard-library Python 3.12 only.
"""
from __future__ import annotations
import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

VERSION='sillage_off_flavor_evidence_v2'
SNAPSHOT_DATE='2026-11-30'
SOURCE_MARKETS={'FR','US','JP','KR','AE'}
# The exact evidence field changes the strength and semantics of a match.
FIELD_REL={
 'product_name':'PRODUCT_NAME_MENTION',
 'ingredients_text':'INGREDIENT_TEXT_MENTION',
 'ingredients_tags':'INGREDIENT_TAXONOMY_TAG',
 'categories_tags':'PRODUCT_CATEGORY_TAG',
 'legacy':'PILOT20_LEGACY_MATCH',
}
REL_PRIORITY={'FLAVOR_CLAIM_TEXT':0,'PRODUCT_NAME_MENTION':1,'INGREDIENT_TEXT_MENTION':2,
              'INGREDIENT_TAXONOMY_TAG':3,'PRODUCT_CATEGORY_TAG':4,'PILOT20_LEGACY_MATCH':5}
CUE_REGEX=re.compile(r'\b(?:flavou?red|flavou?r|flavo?ur(?:ed)?|taste|tasting|aroma|arome|saveur|gout|parfum|sabor|sapore|geschmack|smaak)\b|味|風味',re.I)
# Do not interpret textual similarity of a country, recipe, or brand as a verified food launch.
AMBIGUOUS={'SALT','MILK','CREAM','BUTTER','SUGAR','RICE','OAT','VINEGAR','WALNUT','DATE_FRUIT','ROSE','MINT','BLACK_TEA','GREEN_TEA'}
OVERLAP_PAIRS={frozenset(x) for x in [
 ('FLV_BLACK_SESAME','FLV_SESAME'),('FLV_GRAPEFRUIT','FLV_GRAPE'),
 ('FLV_ROSEHIP','FLV_ROSE'),('FLV_DUBAI_CHOCOLATE','FLV_CHOCOLATE'),
 ('FLV_SALTED_CARAMEL','FLV_CARAMEL'),('FLV_SMOKED_PAPRIKA','FLV_PAPRIKA'),
 ('FLV_PISTACHIO_CREAM','FLV_PISTACHIO'),('FLV_ALMOND_BUTTER','FLV_ALMOND'),
 ('FLV_PEANUT_BUTTER','FLV_PEANUT'),('FLV_MATCHA_LATTE','FLV_MATCHA'),
 ('FLV_PISTACHIO_CHOCOLATE','FLV_PISTACHIO'),('FLV_PISTACHIO_CHOCOLATE','FLV_CHOCOLATE'),
 ('FLV_BLACK_GARLIC','FLV_GARLIC'),('FLV_STAR_ANISE','FLV_ANISE'),
 ('FLV_PUMPKIN_SPICE','FLV_PUMPKIN'),('FLV_ELDERFLOWER','FLV_ELDERBERRY'),
]}
FIELDS=['barcode','product_name','brands','ingredients_text','ingredients_tags','categories_tags',
 'countries_tags','markets_declared','created_datetime_off_record','last_modified_datetime_off_record',
 'source_url','source_license','snapshot_sha256','selected_source_row','number_of_concept_matches',
 'number_of_distinct_concepts','concept_ids_candidate','has_valid_categories',
 'has_ingredient_metadata','has_declared_market','strict_food_knowledge_candidate','barcode_metadata_variation']
LEGACY_FIELDS=['source_row','candidate_id','concept_id','concept_label','barcode','product_name',
 'markets_declared','matched_term','match_fields','match_review_status','semantic_evidence',
 'has_valid_categories','has_ingredient_metadata','has_declared_market',
 'strict_food_knowledge_candidate','qa_flags','source_url']
ACCENTS=str.maketrans({
 'é':'e','è':'e','ê':'e','ë':'e','à':'a','â':'a','ä':'a','á':'a',
 'î':'i','ï':'i','í':'i','ì':'i','ô':'o','ö':'o','ó':'o','ò':'o',
 'ù':'u','û':'u','ü':'u','ú':'u','ç':'c','ñ':'n','ã':'a','õ':'o',
 'ø':'o','œ':'oe','æ':'ae','ß':'ss','ğ':'g','ı':'i',
 })
def norm(s):
 return unicodedata.normalize('NFKC',str(s or '')).casefold().translate(ACCENTS)
def sha256(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def stamp():return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
def one_csv(path):
 with open(path,encoding='utf-8-sig',newline='') as f:
  for r in csv.DictReader(f):yield r
def csv_count(path):
 with open(path,encoding='utf-8-sig',newline='') as f: return sum(1 for _ in csv.DictReader(f))
def valid_iso(s):
 try: return dt.datetime.fromisoformat(str(s).replace('Z','+00:00')).date().isoformat()
 except Exception: return None

def resolve_inputs(args):
 if args.products and args.links: return Path(args.products),Path(args.links)
 root=Path(args.project_root).resolve()
 candidates=sorted((root/'SILLAGE_DATA_MASTER_V1'/'03_clean'/'products'/'off_pilot20').glob('run_*'))
 for p in reversed(candidates):
  a=p/'off_products_unique_candidates.csv';b=p/'off_concept_product_links_candidates.csv'
  if a.is_file() and b.is_file():return a,b
 a=root/'off_products_unique_candidates.csv';b=root/'off_concept_product_links_candidates.csv'
 if a.exists() and b.exists():return a,b
 raise FileNotFoundError('OFF V1 clean inputs not found: pass --products and --links explicitly')

def compile_lexicon(path):
 raw=json.loads(Path(path).read_text(encoding='utf-8'))['concepts']
 concepts={x['concept_id']:x for x in raw}
 alias_to_fids=collections.defaultdict(set)
 latin_aliases=[];jp_aliases=[]
 for x in raw:
  for alias in x['aliases']:
   a=norm(alias).strip()
   if not a or len(a)<2:continue
   # Latin 2 chars cause many unintended matches in brands or text.
   if re.search('[a-z]',a) and len(a)<3: continue
   alias_to_fids[a].add(x['concept_id'])
 for a in alias_to_fids:
  if re.search('[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0600-\u06ff\u0e00-\u0e7f]',a):
   if len(a)>=2:jp_aliases.append(a)
  else:latin_aliases.append(a)
 latin_aliases.sort(key=lambda s:(-len(s),s));jp_aliases.sort(key=lambda s:(-len(s),s))
 # Names and raw ingredients use exact lexical boundaries; tags are split first.
 latin_pat=re.compile(r'(?<![\w])(?:'+ '|'.join(re.escape(a) for a in latin_aliases)+r')(?![\w])')
 jp_pat=re.compile('|'.join(re.escape(a) for a in jp_aliases)) if jp_aliases else None
 return concepts,alias_to_fids,latin_pat,jp_pat

def lexical_hits(value, latin_pat, jp_pat, alias_map, field):
 t=norm(value)
 if not t:return []
 # Ingredient/category taxonomies: en:foo-bar is a unit; use token words to
 # match localized compound tags, but don't treat a product-level category as ingredient.
 if field.endswith('_tags'):
  pieces=[]
  off=0
  for token in t.split(','):
   val=token.split(':',1)[-1].replace('-', ' ').replace('_',' ')
   pieces.append(val)
  t=' | '.join(pieces)
 hits=[]; seen=set()
 for pat in (latin_pat,jp_pat):
  if pat is None:continue
  for m in pat.finditer(t):
   a=m.group(0)
   for fid in alias_map.get(a,()):
    k=(fid,field)
    if k in seen:continue
    seen.add(k)
    relation=FIELD_REL[field]
    if field in ('product_name','ingredients_text'):
     left=t[max(0,m.start()-30):m.start()]
     right=t[m.end():min(len(t),m.end()+22)]
     if CUE_REGEX.search(left) or CUE_REGEX.search(right):
      relation='FLAVOR_CLAIM_TEXT'
    ctx=t[max(0,m.start()-48):min(len(t),m.end()+48)]
    hits.append((fid,field,a,m.start(),relation,ctx))
 return hits

def create_schema(conn):
 conn.executescript('''
 PRAGMA foreign_keys=ON;
 CREATE TABLE off_products(
  barcode TEXT PRIMARY KEY,product_name TEXT,brands TEXT,ingredients_text TEXT,
  ingredients_tags TEXT,categories_tags TEXT,countries_tags TEXT,markets_declared TEXT,
  created_datetime_off_record TEXT,last_modified_datetime_off_record TEXT,
  source_url TEXT,source_license TEXT,snapshot_sha256 TEXT,selected_source_row TEXT,
  number_of_concept_matches TEXT,number_of_distinct_concepts TEXT,concept_ids_candidate TEXT,
  has_valid_categories TEXT,has_ingredient_metadata TEXT,has_declared_market TEXT,
  strict_food_knowledge_candidate TEXT,barcode_metadata_variation TEXT);
 CREATE TABLE off_legacy_pilot_links(
  source_row TEXT,candidate_id TEXT PRIMARY KEY,concept_id TEXT,concept_label TEXT,
  barcode TEXT NOT NULL REFERENCES off_products(barcode),product_name TEXT,
  markets_declared TEXT,matched_term TEXT,match_fields TEXT,match_review_status TEXT,
  semantic_evidence TEXT,has_valid_categories TEXT,has_ingredient_metadata TEXT,
  has_declared_market TEXT,strict_food_knowledge_candidate TEXT,qa_flags TEXT,source_url TEXT);
 CREATE INDEX ix_legacy_barcode ON off_legacy_pilot_links(barcode);
 CREATE TABLE flavor_concepts(
  concept_id TEXT PRIMARY KEY,canonical_name TEXT NOT NULL,concept_type TEXT NOT NULL,
  origin_rule TEXT NOT NULL,approved_v4 INTEGER NOT NULL DEFAULT 0,review_status TEXT NOT NULL);
 CREATE TABLE flavor_aliases(
  concept_id TEXT REFERENCES flavor_concepts(concept_id),alias TEXT NOT NULL,
  alias_norm TEXT NOT NULL,PRIMARY KEY(concept_id,alias_norm));
 CREATE TABLE off_declared_markets(
  barcode TEXT REFERENCES off_products(barcode),country_iso2 TEXT NOT NULL,
  geo_basis TEXT NOT NULL DEFAULT 'OFF_DECLARED_COUNTRY_NOT_VERIFIED_SALES',
  PRIMARY KEY(barcode,country_iso2));
 CREATE INDEX ix_countries_market ON off_declared_markets(country_iso2,barcode);
 CREATE TABLE flavor_mentions(
  barcode TEXT NOT NULL REFERENCES off_products(barcode),concept_id TEXT REFERENCES flavor_concepts(concept_id),
  source_field TEXT NOT NULL,matched_alias TEXT,match_pos INTEGER,
  relation_type TEXT NOT NULL,evidence_context TEXT,review_status TEXT NOT NULL,
  PRIMARY KEY(barcode,concept_id,source_field));
 CREATE INDEX ix_mentions_concept ON flavor_mentions(concept_id,barcode);
 CREATE TABLE flavor_product_links(
  barcode TEXT NOT NULL REFERENCES off_products(barcode),concept_id TEXT REFERENCES flavor_concepts(concept_id),
  best_relation_type TEXT NOT NULL,matched_fields TEXT NOT NULL,
  aliases TEXT,legacy_pilot_support INTEGER NOT NULL DEFAULT 0,
  review_status TEXT NOT NULL DEFAULT 'LEXICAL_CANDIDATE_NOT_VALIDATED',
  PRIMARY KEY(barcode,concept_id));
 CREATE INDEX ix_flavor_links_concept ON flavor_product_links(concept_id,barcode);
 CREATE TABLE flavor_associations(
  barcode TEXT REFERENCES off_products(barcode),concept_id_a TEXT REFERENCES flavor_concepts(concept_id),
  concept_id_b TEXT REFERENCES flavor_concepts(concept_id),
  association_type TEXT NOT NULL DEFAULT 'CO_MENTION_IN_PRODUCT_NAME_NOT_RECIPE_PROOF',
  review_status TEXT NOT NULL DEFAULT 'ASSOCIATION_CANDIDATE',
  PRIMARY KEY(barcode,concept_id_a,concept_id_b));
 CREATE TABLE flavor_discovery_tags(
  tag TEXT PRIMARY KEY,distinct_product_count INTEGER NOT NULL,
  proposal_type TEXT NOT NULL,review_status TEXT NOT NULL DEFAULT 'UNVALIDATED_DISCOVERY',
  evidence_sample_barcode TEXT);
 CREATE TABLE off_product_created_events(
  barcode TEXT REFERENCES off_products(barcode),concept_id TEXT REFERENCES flavor_concepts(concept_id),
  record_created_date TEXT NOT NULL,source_event_type TEXT NOT NULL,
  as_of_validated INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(barcode,concept_id));
 CREATE TABLE monthly_off_record_events(
  concept_id TEXT REFERENCES flavor_concepts(concept_id),country_iso2 TEXT,
  month_start TEXT NOT NULL,off_record_creation_count INTEGER NOT NULL,
  snapshot_date TEXT NOT NULL,geo_basis TEXT NOT NULL,
  event_semantics TEXT NOT NULL,as_of_validated INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(concept_id,country_iso2,month_start));
 CREATE TABLE off_country_presence(
  concept_id TEXT REFERENCES flavor_concepts(concept_id),country_iso2 TEXT NOT NULL,
  distinct_products INTEGER NOT NULL,distinct_brands INTEGER NOT NULL,
  first_off_record_created TEXT,last_off_record_created TEXT,
  geo_basis TEXT NOT NULL,interpretation TEXT NOT NULL,
  PRIMARY KEY(concept_id,country_iso2));
 CREATE TABLE m2_off_unlabeled_features(
  concept_id TEXT REFERENCES flavor_concepts(concept_id),country_iso2 TEXT,
  distinct_products INTEGER NOT NULL,distinct_brands INTEGER NOT NULL,
  distinct_category_tag_sets INTEGER NOT NULL,
  products_with_other_flavor_mentions INTEGER NOT NULL,
  off_records_created_last_12m INTEGER NOT NULL,
  feature_snapshot_date TEXT NOT NULL,has_true_buzz_label INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(concept_id,country_iso2));
 CREATE TABLE provenance(
  key TEXT PRIMARY KEY,value TEXT NOT NULL);
 CREATE VIEW v_m1_flavor_evidence AS
 SELECT f.concept_id,c.canonical_name,p.barcode,p.product_name,p.brands,
 p.markets_declared,p.created_datetime_off_record,p.last_modified_datetime_off_record,
 f.best_relation_type,f.matched_fields,f.aliases,f.review_status,p.source_url
 FROM flavor_product_links f JOIN off_products p ON f.barcode=p.barcode
 JOIN flavor_concepts c ON c.concept_id=f.concept_id;
 CREATE VIEW v_m4_country_presence AS
 SELECT p.*,c.canonical_name FROM off_country_presence p
 JOIN flavor_concepts c ON c.concept_id=p.concept_id;
 ''')

def export_query(conn,query,path):
 cur=conn.execute(query)
 with path.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow([c[0] for c in cur.description]);count=0
  while True:
   rows=cur.fetchmany(1500)
   if not rows:break
   w.writerows(rows);count+=len(rows)
 return count

def build(args):
 products_file,links_file=resolve_inputs(args)
 lexicon_file=Path(args.lexicon or Path(__file__).with_name('off_flavor_lexicon_v2.json'))
 if not products_file.exists() or not links_file.exists() or not lexicon_file.exists():
  raise FileNotFoundError((products_file,links_file,lexicon_file))
 out=(Path(args.out_dir).resolve() if args.out_dir else Path(args.project_root).resolve()/'SILLAGE_DATA_MASTER_V1'/'04_master'/('off_flavors_v2_'+stamp()))
 # exclusive new directory: cannot overwrite existing work
 out.mkdir(parents=True,exist_ok=False)
 concepts,alias_map,latin_pat,jp_pat=compile_lexicon(lexicon_file)
 db=out/'sillage_off_flavor_evidence_v2.sqlite'
 con=sqlite3.connect(db)
 con.execute('PRAGMA journal_mode=DELETE')
 con.execute('PRAGMA synchronous=OFF')
 con.execute('PRAGMA temp_store=MEMORY')
 create_schema(con)
 con.executemany('INSERT INTO flavor_concepts VALUES (?,?,?,?,0,?)',[(x['concept_id'],x['canonical_name'],x['concept_type'],x['origin'],'CURATED_LEXICON_NOT_APPROVED') for x in concepts.values()])
 con.executemany('INSERT OR IGNORE INTO flavor_aliases VALUES (?,?,?)',[(x['concept_id'],a,norm(a)) for x in concepts.values() for a in x['aliases']])
 con.commit()
 product_fields=','.join(FIELDS)
 ins_products='INSERT INTO off_products VALUES ('+','.join('?'*len(FIELDS))+')'
 ins_mentions='INSERT OR IGNORE INTO flavor_mentions VALUES (?,?,?,?,?,?,?,?)'
 ins_links='INSERT OR REPLACE INTO flavor_product_links VALUES (?,?,?,?,?,?,?)'
 ins_assocs='INSERT OR IGNORE INTO flavor_associations VALUES (?,?,?,?,?)'
 stats=collections.Counter()
 sample_codes=[]
 tag_counts=collections.Counter();tag_sample={}
 allproducts=set()
 productbuf=[];mktbuf=[];mentionsbuf=[];linksbuf=[];pairbuf=[];datebuf=[]
 # Keep exact identifiers for country scope; unknown is NOT re-labelled JP, FR, etc.
 for r in one_csv(products_file):
  bc=r['barcode'].strip()
  if bc in allproducts: raise ValueError('Duplicated barcode: '+bc)
  allproducts.add(bc);stats['product_rows']+=1
  productbuf.append(tuple(r.get(k,'') for k in FIELDS))
  countrylist=[]
  if r.get('markets_declared'):
   for m in r['markets_declared'].split('|'):
    m=m.strip()
    if m in SOURCE_MARKETS:countrylist.append(m)
    elif m: raise ValueError('Unexpected market declared: '+m)
  for c in set(countrylist):mktbuf.append((bc,c))
  # For discovery, preserve source ingredient taxonomy tokens WITHOUT promotion
  for token in set(t.strip() for t in (r.get('ingredients_tags') or '').split(',') if t.strip()):
   tag_counts[token]+=1
   tag_sample.setdefault(token,bc)
  byfid={}; named_hits=[]
  for field in ('product_name','ingredients_text','ingredients_tags','categories_tags'):
   value=r.get(field) or ''
   if not value:continue
   for fid,field,alias,pos,rel,ctx in lexical_hits(value,latin_pat,jp_pat,alias_map,field):
    if fid not in concepts:continue
    entry=byfid.setdefault(fid,{'relations':[],'fields':set(),'aliases':set(),'named':False})
    entry['relations'].append(rel);entry['fields'].add(field);entry['aliases'].add(alias)
    if field=='product_name':entry['named']=True;named_hits.append((fid,pos))
    review='AMBIGUOUS_LEXICAL_REVIEW' if fid[4:] in AMBIGUOUS else 'LEXICAL_CANDIDATE_NOT_VALIDATED'
    mentionsbuf.append((bc,fid,field,alias,pos,rel,ctx,review))
  for fid,obj in byfid.items():
   best=min(obj['relations'],key=lambda x:REL_PRIORITY[x])
   linksbuf.append((bc,fid,best,'|'.join(sorted(obj['fields'])),'|'.join(sorted(obj['aliases'])),0,
                    'AMBIGUOUS_LEXICAL_REVIEW' if fid[4:] in AMBIGUOUS else 'LEXICAL_CANDIDATE_NOT_VALIDATED'))
   created=valid_iso(r.get('created_datetime_off_record'))
   if created:datebuf.append((bc,fid,created,'OFF_RECORD_CREATED_NOT_PRODUCT_LAUNCH'))
  # Real name co-occurrence only (ingredients-tags enumerations are NOT flavor blends)
  named=sorted({fid for fid,pos in named_hits})
  if 1<len(named)<=12:
   for i,fa in enumerate(named):
    for fb in named[i+1:]:
     if frozenset((fa,fb)) in OVERLAP_PAIRS:continue
     pairbuf.append((bc,fa,fb,'CO_MENTION_IN_PRODUCT_NAME_NOT_RECIPE_PROOF','ASSOCIATION_CANDIDATE'))
  if len(named)>12:stats['products_over12_name_concepts_review']+=1
  if byfid:stats['products_with_lexical_flavor']+=1
  if len(byfid)>=2:stats['products_with_multiconcept_candidate']+=1
  if stats['product_rows']%1500==0:
   con.executemany(ins_products,productbuf)
   con.executemany('INSERT OR IGNORE INTO off_declared_markets (barcode,country_iso2) VALUES (?,?)',mktbuf)
   con.executemany(ins_mentions,mentionsbuf)
   con.executemany(ins_links,linksbuf)
   con.executemany(ins_assocs,pairbuf)
   con.executemany('INSERT OR IGNORE INTO off_product_created_events (barcode,concept_id,record_created_date,source_event_type) VALUES (?,?,?,?)',datebuf)
   con.commit()
   productbuf=[];mktbuf=[];mentionsbuf=[];linksbuf=[];pairbuf=[];datebuf=[]
   if stats['product_rows']%15000==0:print('OFF products',stats['product_rows'],'processed',flush=True)
 if productbuf:
  con.executemany(ins_products,productbuf)
  con.executemany('INSERT OR IGNORE INTO off_declared_markets (barcode,country_iso2) VALUES (?,?)',mktbuf)
  con.executemany(ins_mentions,mentionsbuf);con.executemany(ins_links,linksbuf)
  con.executemany(ins_assocs,pairbuf)
  con.executemany('INSERT OR IGNORE INTO off_product_created_events (barcode,concept_id,record_created_date,source_event_type) VALUES (?,?,?,?)',datebuf)
  con.commit()
 print('Products imported',stats['product_rows'],flush=True)
 # Preserve ALL 65,150 original pilot links, including ones the widened matcher cannot recreate.
 legacy_cols=','.join(LEGACY_FIELDS)
 pilot_new_counts=collections.Counter();legacy_buffer=[];pending_fallback={}
 for r in one_csv(links_file):
  if r['barcode'] not in allproducts:
   raise ValueError('Pilot OFF link orphan: '+r['barcode'])
  stats['legacy_link_rows']+=1
  legacy_buffer.append(tuple(r.get(k,'') for k in LEGACY_FIELDS))
  lid=r.get('concept_id','')
  if lid.startswith('TMP_'):
   fid='FLV_'+lid[4:]
   if fid in concepts:
    pilot_new_counts[fid]+=1
    pending_fallback[r['barcode'],fid]=True
  if len(legacy_buffer)>=2000:
   con.executemany('INSERT INTO off_legacy_pilot_links VALUES ('+','.join('?'*len(LEGACY_FIELDS))+')',legacy_buffer)
   con.commit();legacy_buffer=[]
 if legacy_buffer:con.executemany('INSERT INTO off_legacy_pilot_links VALUES ('+','.join('?'*len(LEGACY_FIELDS))+')',legacy_buffer);con.commit()
 # Fallback creates a second path of evidence from the already-cleaned pilot results,
 # explicitly marked legacy and never promoted to a confirmed ingredient.
 fallback=[]
 for bc,fid in pending_fallback:
  if not con.execute('SELECT 1 FROM flavor_product_links WHERE barcode=? AND concept_id=?',(bc,fid)).fetchone():
   fallback.append((bc,fid,'PILOT20_LEGACY_MATCH','legacy','',1,'PILOT20_LEGACY_UNVERIFIED'))
 con.executemany(ins_links,fallback)
 con.execute("UPDATE flavor_product_links SET legacy_pilot_support=1 WHERE EXISTS(SELECT 1 FROM off_legacy_pilot_links l WHERE l.barcode=flavor_product_links.barcode AND ('FLV_' || substr(l.concept_id,5))=flavor_product_links.concept_id)")
 # Legacy fallbacks are NOT included in lexical mention count, and the company/market
 # counts identify whether the concept link is a legacy-only candidate.
 con.commit();stats['legacy_fallback_links']=len(fallback)
 # All source tags are preserved in off_products. A count >= 5 enters a separate
 # discovery queue, but does not generate an invented approved flavor.
 disc=[]
 for tag,count in sorted(tag_counts.items(),key=lambda x:(-x[1],x[0])):
  if count<5:continue
  kind=('ADDITIVE_OR_PROCESSING' if re.search(r'(^[a-z]{2}:e\d|emulsif|stabili|vitamin|acid|colour|flavou?r|preserv)',tag,re.I)
        else 'TAXONOMY_OR_INGREDIENT_REVIEW')
  disc.append((tag,count,kind,'UNVALIDATED_DISCOVERY',tag_sample.get(tag)))
 con.executemany('INSERT INTO flavor_discovery_tags VALUES (?,?,?,?,?)',disc)
 con.commit()
 print('Saved discovery ingredient tags:',len(disc),flush=True)
 # Aggregated OFF record creation dates, by **DECLARED** market.
 con.execute('''INSERT INTO monthly_off_record_events
   (concept_id,country_iso2,month_start,off_record_creation_count,snapshot_date,geo_basis,event_semantics)
   SELECT e.concept_id,c.country_iso2,substr(e.record_created_date,1,7)||'-01',COUNT(*),?,
     'OFF_DECLARED_COUNTRY_NOT_VERIFIED_SALES','OFF_RECORD_CREATED_NOT_PRODUCT_LAUNCH'
   FROM off_product_created_events e JOIN off_declared_markets c ON e.barcode=c.barcode
   GROUP BY e.concept_id,c.country_iso2,substr(e.record_created_date,1,7)''',(SNAPSHOT_DATE,))
 con.commit()
 con.execute('''INSERT INTO off_country_presence
   SELECT l.concept_id,c.country_iso2,COUNT(DISTINCT l.barcode),
   COUNT(DISTINCT NULLIF(p.brands,'')),MIN(substr(p.created_datetime_off_record,1,10)),
   MAX(substr(p.created_datetime_off_record,1,10)),
   'OFF_DECLARED_COUNTRY_NOT_VERIFIED_SALES','DOCUMENTARY_PRESENCE_DECLARED_COUNTRY_NOT_SALES'
   FROM flavor_product_links l JOIN off_products p ON l.barcode=p.barcode
   JOIN off_declared_markets c ON c.barcode=l.barcode
   GROUP BY l.concept_id,c.country_iso2''')
 con.commit()
 con.execute('''INSERT INTO m2_off_unlabeled_features
   SELECT z.concept_id,z.country_iso2,COUNT(DISTINCT z.barcode),
      COUNT(DISTINCT NULLIF(z.brands,'')),COUNT(DISTINCT NULLIF(z.categories_tags,'')),
      COUNT(DISTINCT CASE WHEN z.n_concepts>1 THEN z.barcode ELSE NULL END),
      COUNT(DISTINCT CASE WHEN z.created_date>='2025-12-01' AND z.created_date<='2026-11-30' THEN z.barcode ELSE NULL END),
      ?,0
   FROM (SELECT l.concept_id,c.country_iso2,l.barcode,p.brands,p.categories_tags,
       substr(p.created_datetime_off_record,1,10) created_date,
       bc.n_concepts
       FROM flavor_product_links l JOIN off_products p ON p.barcode=l.barcode
       JOIN off_declared_markets c ON c.barcode=l.barcode
       JOIN (SELECT barcode,COUNT(*) n_concepts FROM flavor_product_links GROUP BY barcode) bc ON bc.barcode=l.barcode) z
   GROUP BY z.concept_id,z.country_iso2''',(SNAPSHOT_DATE,))
 con.commit()
 # Snapshot source and other guarded limitations.
 manifest={
 'version':VERSION,'created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
 'source_products_file':str(products_file.resolve()),'source_links_file':str(links_file.resolve()),
 'source_lexicon_file':str(lexicon_file.resolve()),'source_sha256':{
 'products':sha256(products_file),'pilot_links':sha256(links_file),'lexicon':sha256(lexicon_file)},
 'source_scope':'63,374 products selected for 20 OFF pilot concepts; NOT full OFF export',
 'status':'CANDIDATE_FLAVOR_EVIDENCE_NOT_TRAINING_APPROVED',
 'warnings':[
 'All entries are from the 20-concept-prefiltered OFF pilot. New flavor counts are biased by that selection.',
 'Product name, ingredient text, taxonomy and declared flavor all count as DISTINCT kinds of textual candidate evidence.',
 'Multiple flavors per product and name-level co-mentions are recorded; not proof of recipe or preferences.',
 'OFF created_datetime is the database record timestamp, NOT launch, sales, or a longitudinal history of popularity.',
 'OFF country tags are supplier/user declarations, NOT verified sale locations. Unstated market remains NULL.',
 'No country assigned based on language, origin, brand or product category.',
 'No concepts automatically approved for common V4; Japanese crosswalk through FLV IDs is provisional.',
 'M2 labels and M3 true time series are NOT fabricated; monthly OFF events are record creation metadata.',
 'M5 documents for retrieval are candidates, not an embedded/verified RAG index.',
 'ODbL 1.0 obligations and source-specific rights require confirmation.',
 'Original files and databases were not overwritten; no Git; no training.',
 ]}
 for k,v in [('source_products_sha256',manifest['source_sha256']['products']),('source_pilot_links_sha256',manifest['source_sha256']['pilot_links']),('source_lexicon_sha256',manifest['source_sha256']['lexicon']),('scope','OFF_PILOT20_PREFILTERED_NOT_FULL_OFF'),('snapshot_date',SNAPSHOT_DATE)]:
  con.execute('INSERT INTO provenance VALUES (?,?)',(k,v))
 con.commit()
 counts={t:con.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in [
 'off_products','off_legacy_pilot_links','flavor_concepts','flavor_aliases','off_declared_markets',
 'flavor_mentions','flavor_product_links','flavor_associations','flavor_discovery_tags',
 'off_product_created_events','monthly_off_record_events','off_country_presence','m2_off_unlabeled_features']}
 manifest['counts']=counts
 manifest['integrity']={
 'sqlite':con.execute('PRAGMA integrity_check').fetchone()[0],
 'foreign_keys':con.execute('PRAGMA foreign_key_check').fetchone(),
 'orphan_legacy_links':con.execute('SELECT COUNT(*) FROM off_legacy_pilot_links l LEFT JOIN off_products p ON l.barcode=p.barcode WHERE p.barcode IS NULL').fetchone()[0],
 'orphan_flavor_links':con.execute('SELECT COUNT(*) FROM flavor_product_links l LEFT JOIN off_products p ON l.barcode=p.barcode WHERE p.barcode IS NULL').fetchone()[0],
 'market_link_rows':counts['off_declared_markets'],
 'products_without_declared_market':con.execute('SELECT COUNT(*) FROM off_products p WHERE NOT EXISTS (SELECT 1 FROM off_declared_markets m WHERE m.barcode=p.barcode)').fetchone()[0],
 'products_with_at_least_one_candidate':con.execute('SELECT COUNT(DISTINCT barcode) FROM flavor_product_links').fetchone()[0],
 'concepts_with_candidate_evidence':con.execute('SELECT COUNT(DISTINCT concept_id) FROM flavor_product_links').fetchone()[0],
 'concepts_with_country_evidence':con.execute('SELECT COUNT(DISTINCT concept_id) FROM off_country_presence').fetchone()[0],
 'name_level_concepts':con.execute("SELECT COUNT(DISTINCT concept_id) FROM flavor_mentions WHERE source_field='product_name'").fetchone()[0],
 'country_counts':dict(con.execute('SELECT country_iso2,COUNT(*) FROM off_declared_markets GROUP BY country_iso2').fetchall()),
 'relation_counts':dict(con.execute('SELECT best_relation_type,COUNT(*) FROM flavor_product_links GROUP BY best_relation_type').fetchall())
 }
 if counts['off_products']!=63374 or counts['off_legacy_pilot_links']!=65150:
  # No false "validated" claim on unexpected inputs, even though script supports versioned runs.
  manifest['input_coverage_warning']='Observed row counts differ from recorded pilot expectations.'
 assert manifest['integrity']['sqlite']=='ok' and manifest['integrity']['foreign_keys'] is None
 assert manifest['integrity']['orphan_legacy_links']==0 and manifest['integrity']['orphan_flavor_links']==0
 assert counts['off_products']==stats['product_rows']==len(allproducts)
 assert counts['off_legacy_pilot_links']==stats['legacy_link_rows']
 # Deliver 5 functional interfaces, with explicit semantic non-equivalences.
 export_counts={}
 export_counts['m1_flavor_product_evidence_v2.csv']=export_query(con,'''
  SELECT l.concept_id,c.canonical_name,p.barcode,p.product_name,p.brands,
  p.markets_declared,'OFF_DECLARED_COUNTRY_NOT_VERIFIED_SALES' AS geo_basis,
  p.created_datetime_off_record,'OFF_RECORD_CREATED_NOT_PRODUCT_LAUNCH' AS date_type,
  l.best_relation_type,l.matched_fields,l.aliases,l.legacy_pilot_support,l.review_status,
  p.source_url,p.source_license
  FROM flavor_product_links l JOIN flavor_concepts c USING(concept_id)
  JOIN off_products p USING(barcode) ORDER BY l.concept_id,p.barcode''',out/'m1_flavor_product_evidence_v2.csv')
 export_counts['m2_flavor_features_unlabeled_v2.csv']=export_query(con,'''
  SELECT f.*,c.canonical_name,'FEATURES_UNLABELED_NOT_TRAINING_READY' AS status
  FROM m2_off_unlabeled_features f JOIN flavor_concepts c USING(concept_id)
  ORDER BY f.concept_id,f.country_iso2''',out/'m2_flavor_features_unlabeled_v2.csv')
 export_counts['m3_off_record_creation_monthly_v2.csv']=export_query(con,'''
  SELECT e.*,c.canonical_name FROM monthly_off_record_events e
  JOIN flavor_concepts c USING(concept_id)
  ORDER BY e.concept_id,e.country_iso2,e.month_start''',out/'m3_off_record_creation_monthly_v2.csv')
 export_counts['m4_flavor_declared_market_presence_v2.csv']=export_query(con,'''
  SELECT p.*,c.canonical_name FROM off_country_presence p
  JOIN flavor_concepts c USING(concept_id)
  ORDER BY p.concept_id,p.country_iso2''',out/'m4_flavor_declared_market_presence_v2.csv')
 export_counts['flavor_associations_name_cooccurrence_v2.csv']=export_query(con,'''
  SELECT a.*,p.product_name,p.markets_declared,p.source_url
  FROM flavor_associations a JOIN off_products p USING(barcode)
  ORDER BY a.barcode,a.concept_id_a,a.concept_id_b''',out/'flavor_associations_name_cooccurrence_v2.csv')
 export_counts['flavor_discovery_tags_review_v2.csv']=export_query(con,'''
  SELECT * FROM flavor_discovery_tags ORDER BY distinct_product_count DESC,tag''',out/'flavor_discovery_tags_review_v2.csv')
 export_counts['flavor_concepts_v2.csv']=export_query(con,'''
  SELECT *, (SELECT COUNT(DISTINCT barcode) FROM flavor_product_links l
    WHERE l.concept_id=c.concept_id) AS product_links FROM flavor_concepts c
  ORDER BY canonical_name''',out/'flavor_concepts_v2.csv')
 export_counts['flavor_mentions_examples_v2.csv']=export_query(con,'''
  SELECT barcode,concept_id,source_field,matched_alias,match_pos,relation_type,evidence_context,review_status
  FROM flavor_mentions WHERE source_field='product_name'
  ORDER BY barcode,concept_id''',out/'flavor_mentions_examples_v2.csv')
 export_counts['crosswalk_japan_flavor_review_v2.csv']=export_query(con,'''
  SELECT c.concept_id,c.canonical_name,c.origin_rule,c.review_status,
  CASE WHEN c.origin_rule='JAPAN_V2_CURATED_SHARED' THEN 'SAME_CURATED_FLAVOR_IDENTIFIER_AS_JAPAN_V2'
       ELSE 'NOT_VERIFIED_AGAINST_JAPAN_FAMILY_CONCEPTS' END AS crosswalk_hint,
  0 AS approved
  FROM flavor_concepts c ORDER BY c.concept_id''',out/'crosswalk_japan_flavor_review_v2.csv')
 # Retrieval: each product becomes a source-referenced document, not a synthesized fact.
 with (out/'m5_off_flavor_rag_evidence_v2.jsonl').open('w',encoding='utf-8') as f:
  cur=con.execute('''SELECT p.barcode,p.product_name,p.brands,p.ingredients_text,p.ingredients_tags,
     p.categories_tags,p.countries_tags,p.markets_declared,p.created_datetime_off_record,
     p.last_modified_datetime_off_record,p.source_url,p.source_license,
     GROUP_CONCAT(DISTINCT l.concept_id) concept_ids
     FROM off_products p LEFT JOIN flavor_product_links l USING(barcode)
     GROUP BY p.barcode ORDER BY p.barcode''')
  n=0
  for row in cur:
   keys=['barcode','product_name','brands','ingredients_text','ingredients_tags','categories_tags','countries_tags',
      'markets_declared','created_datetime_off_record','last_modified_datetime_off_record','source_url','source_license','concept_ids_candidate']
   item=dict(zip(keys,row));item['record_type']='OFF_PRODUCT_SOURCE_EVIDENCE';item['retrieval_approved']=False
   item['geographic_caution']='Declared markets are documentary attributes, not confirmed sales'
   item['temporal_caution']='OFF record creation and modification dates are not product launches'
   f.write(json.dumps(item,ensure_ascii=False)+'\n');n+=1
  export_counts['m5_off_flavor_rag_evidence_v2.jsonl']=n
 manifest['exports']=export_counts
 # Provenance across exported data
 manifest['outputs_sha256']={p.name:sha256(p) for p in out.iterdir() if p.is_file() and p.name not in ('qa_off_flavors_v2.json','MANIFEST_SHA256.json')}
 (out/'qa_off_flavors_v2.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 # Completeness marker is written only after all checks and files succeed.
 (out/'.COMPLETED').write_text(VERSION+'\n'+dt.datetime.now(dt.timezone.utc).isoformat()+'\n',encoding='utf-8')
 print('\n=== SILLAGE OFF FLAVOR EVIDENCE V2 ===')
 print('OUTPUT:',out)
 for k in ('off_products','off_legacy_pilot_links','flavor_concepts','flavor_product_links','flavor_mentions','flavor_associations','flavor_discovery_tags'):
  print(k,counts[k])
 print('Markets:',manifest['integrity']['country_counts'])
 print('Concepts WITH product evidence:',manifest['integrity']['concepts_with_candidate_evidence'])
 print('SQLite integrity:',manifest['integrity']['sqlite'],'; orphan legacy links:',manifest['integrity']['orphan_legacy_links'])
 print('M1-M5 exports:',export_counts)
 print('RAW untouched. GT+JP+master untouched. NO GIT. NO TRAINING.')
 con.close()
 return out,manifest

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--project-root',default='.',help='Project root containing SILLAGE_DATA_MASTER_V1')
 ap.add_argument('--products',help='clean OFF unique products CSV')
 ap.add_argument('--links',help='clean OFF pilot concept-product link CSV')
 ap.add_argument('--lexicon',help='lexicon JSON (provided adjacent to this script)')
 ap.add_argument('--out-dir',help='new output directory, must not exist')
 args=ap.parse_args()
 build(args)
if __name__=='__main__':main()

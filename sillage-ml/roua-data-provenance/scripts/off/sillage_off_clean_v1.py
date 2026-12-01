#!/usr/bin/env python3
"""SILLAGE DATA MASTER V1 — Open Food Facts pilot 20: non-destructive descriptive cleaning.

Reads an existing archived *candidate* CSV, never the large bulk export. Does not
call network/Git/ML and never modifies a source. Creates an immutable UTC run.

Run from Givaudan project root:
  py -3.12 SILLAGE_DATA_MASTER_V1/tools/sillage_off_clean_v1.py

Optional arguments:
  --input /path/to/off_product_candidates.csv
  --out-base /path/to/new/run/parent
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

VERSION = "sillage_off_clean_v1"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "02_staging/open_food_facts/pilot20/off_product_candidates.csv"
DEFAULT_OUTPUT = ROOT / "03_clean/products/off_pilot20"
EXPECTED_COLUMNS = {
    "candidate_id", "concept_id", "concept_label", "barcode", "product_name", "brands",
    "ingredients_text", "ingredients_tags", "categories_tags", "countries_tags",
    "markets_declared", "match_fields", "match_review_status", "source_url",
    "source_license", "snapshot_sha256"
}
BAD_TAGS = {'', 'en:null', 'en:undefined', 'null', 'undefined', 'none', 'nan', 'n/a'}
MARKETS = {'FR','US','JP','KR','AE'}
ALLOWED_LINK_STATUSES = {
    'CANDIDATE_INGREDIENT_MATCH_TO_REVIEW',
    'CANDIDATE_NAME_OR_CATEGORY_ONLY_REVIEW'
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def tags_ok(s: str) -> bool:
    return any(x.strip().lower() not in BAD_TAGS for x in (s or '').split(','))


def evidence_kind(match_fields: str) -> str:
    fields = set(match_fields.split('|'))
    if {'ingredients_text','ingredients_tags'} & fields:
        return 'INGREDIENT_EVIDENCE_CANDIDATE'
    if {'product_name','categories_tags'} & fields:
        return 'NAME_OR_CATEGORY_CANDIDATE'
    return 'UNEXPLAINED_MATCH_REVIEW'


def market_parse(s: str) -> tuple[list[str], list[str]]:
    original = [x.strip().upper() for x in (s or '').split('|') if x.strip()]
    return sorted(set(x for x in original if x in MARKETS)), sorted(set(x for x in original if x not in MARKETS))


def candidate_score(row: dict) -> tuple:
    """Deterministic representative record ranking, NOT a truth/conflict resolution."""
    markets,_=market_parse(row.get('markets_declared',''))
    core=(bool(row.get('product_name','').strip()),
          bool(row.get('ingredients_text','').strip()) or tags_ok(row.get('ingredients_tags','')),
          tags_ok(row.get('categories_tags','')), bool(markets))
    return (sum(core),sum(len(row.get(x,'').strip())>0 for x in ('brands','ingredients_text','ingredients_tags','categories_tags','countries_tags')),
            row.get('last_modified_datetime_off_record',''),
            # do not modify product code; tie break independent of input order
            row.get('candidate_id',''))


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--input',type=Path,default=DEFAULT_INPUT)
    ap.add_argument('--out-base',type=Path,default=DEFAULT_OUTPUT)
    ap.add_argument('--expect-rows',type=int,default=65150, help='0 disables expected row safety check')
    a=ap.parse_args()
    path=a.input.resolve()
    if not path.is_file():
        sys.exit(f'INTRouvABLE: {path}')
    out_base=a.out_base.resolve()
    if path == out_base or out_base in path.parents:
        sys.exit('INVALID PATH: output under source')

    inp_sha=sha256_file(path)
    with path.open(encoding='utf-8-sig',newline='') as f:
        header=csv.DictReader(f).fieldnames or []
    missing=sorted(EXPECTED_COLUMNS-set(header))
    if missing:
        sys.exit(f'Colonnes manquantes: {missing}. Aucun fichier créé.')

    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    run=out_base / f'run_{stamp}_{inp_sha[:8]}'
    run.mkdir(parents=True,exist_ok=False)

    links_cols=['source_row','candidate_id','concept_id','concept_label','barcode','product_name','markets_declared','matched_term','match_fields',
                'match_review_status','semantic_evidence','has_valid_categories','has_ingredient_metadata','has_declared_market',
                'strict_food_knowledge_candidate','qa_flags','source_url']
    review_cols=links_cols
    prod_cols=['barcode','product_name','brands','ingredients_text','ingredients_tags','categories_tags','countries_tags','markets_declared',
               'created_datetime_off_record','last_modified_datetime_off_record','source_url','source_license','snapshot_sha256',
               'selected_source_row','number_of_concept_matches','number_of_distinct_concepts','concept_ids_candidate',
               'has_valid_categories','has_ingredient_metadata','has_declared_market','strict_food_knowledge_candidate','barcode_metadata_variation']
    links_path=run/'off_concept_product_links_candidates.csv'
    reviews_path=run/'off_links_needing_review.csv'
    products_path=run/'off_products_unique_candidates.csv'
    concepts_path=run/'off_pilot_concepts_observed.csv'
    qa_path=run/'qa_summary.json'

    totals=Counter()
    byconcept=Counter()
    bymarket=Counter()
    byflags=Counter()
    bystatus=Counter()
    by_evidence=Counter()
    representatives={}
    first_signature={}
    conflicts=set()
    multiple=defaultdict(set)
    product_occur=Counter()
    concept_labels={}
    header_count=0

    with path.open('r',encoding='utf-8-sig',newline='') as f, \
         links_path.open('x',encoding='utf-8',newline='') as linkfile, \
         reviews_path.open('x',encoding='utf-8',newline='') as reviewfile:
        reader=csv.DictReader(f)
        lw=csv.DictWriter(linkfile,fieldnames=links_cols)
        rw=csv.DictWriter(reviewfile,fieldnames=review_cols)
        lw.writeheader();rw.writeheader()
        for source_row,row in enumerate(reader,start=2):
            totals['rows']+=1
            barcode=(row.get('barcode') or '').strip()  # STRING: keep leading zeroes
            concept=(row.get('concept_id') or '').strip()
            c_label=(row.get('concept_label') or '').strip()
            byconcept[concept]+=1
            if concept: concept_labels.setdefault(concept,c_label)
            match_fields=row.get('match_fields') or ''
            evidence=evidence_kind(match_fields)
            by_evidence[evidence]+=1
            bystatus[row.get('match_review_status','')]+=1
            valid_cat=tags_ok(row.get('categories_tags',''))
            valid_ing=bool((row.get('ingredients_text') or '').strip()) or tags_ok(row.get('ingredients_tags',''))
            declared, unknown_market=market_parse(row.get('markets_declared',''))
            for m in declared: bymarket[m]+=1 # each product-concept match, NOT unique products or consumer counts
            complete=(bool((row.get('product_name') or '').strip()) and valid_ing and valid_cat and bool(declared))
            if complete: totals['strict_complete_link_candidates']+=1
            if row.get('complete_for_food_knowledge','')=='1': totals['original_complete_flags']+=1
            flags=[]
            if not barcode: flags.append('MISSING_BARCODE')
            if not concept: flags.append('MISSING_CONCEPT_ID')
            if not (row.get('product_name') or '').strip(): flags.append('MISSING_NAME')
            if not valid_ing: flags.append('MISSING_INGREDIENT_METADATA')
            if not valid_cat: flags.append('MISSING_OR_INVALID_CATEGORIES')
            if not declared: flags.append('NO_DECLARED_PILOT_MARKET')
            if unknown_market: flags.append('UNRECOGNIZED_MARKET_CODE')
            if evidence!='INGREDIENT_EVIDENCE_CANDIDATE': flags.append('LINK_REQUIRES_SEMANTIC_VALIDATION')
            if (row.get('match_review_status') or '') not in ALLOWED_LINK_STATUSES: flags.append('UNEXPECTED_ORIGINAL_MATCH_STATUS')
            if row.get('complete_for_food_knowledge','')=='1' and not complete:
                flags.append('ORIGINAL_COMPLETENESS_FLAG_OVERESTIMATED')
            for flag in flags: byflags[flag]+=1
            record={
                'source_row':source_row,
                'candidate_id':row.get('candidate_id',''),
                'concept_id':concept,'concept_label':c_label,'barcode':barcode,
                'product_name':row.get('product_name',''),
                'markets_declared':row.get('markets_declared',''),
                'matched_term':row.get('matched_term',''),
                'match_fields':match_fields,
                'match_review_status':row.get('match_review_status',''),
                'semantic_evidence':evidence,
                'has_valid_categories':int(valid_cat),
                'has_ingredient_metadata':int(valid_ing),
                'has_declared_market':int(bool(declared)),
                'strict_food_knowledge_candidate':int(complete),
                'qa_flags':'|'.join(flags),
                'source_url':row.get('source_url','')
            }
            lw.writerow(record)
            if flags: rw.writerow(record); totals['links_with_qa_flags']+=1
            if barcode:
                product_occur[barcode]+=1
                multiple[barcode].add(concept)
                # Count potentially inconsistent metadata across concept matches. Never silently merge differences.
                sig=(row.get('product_name',''),row.get('brands',''),row.get('ingredients_text',''),
                     row.get('ingredients_tags',''),row.get('categories_tags',''),row.get('countries_tags',''),
                     row.get('markets_declared',''))
                if barcode in first_signature and sig != first_signature[barcode]:
                    conflicts.add(barcode)
                else:
                    first_signature.setdefault(barcode,sig)
                old=representatives.get(barcode)
                if old is None or candidate_score(row)>candidate_score(old[0]):
                    representatives[barcode]=(row,source_row)
            else:
                totals['links_missing_barcode']+=1

    # Safety: unexpected size means investigate before writing completion manifest.
    if a.expect_rows>0 and totals['rows']!=a.expect_rows:
        (run/'INCOMPLETE_EXPECTED_ROWS_MISMATCH.txt').write_text(
            f"Expected {a.expect_rows}; found {totals['rows']}. Review before using outputs.\n",encoding='utf-8')
        raise SystemExit(f"ABORT: attendu {a.expect_rows}, trouvé {totals['rows']}. Sorties non validées: {run}")

    with products_path.open('x',encoding='utf-8',newline='') as pf:
        pw=csv.DictWriter(pf,fieldnames=prod_cols);pw.writeheader()
        for barcode in sorted(representatives):
            row,source_row=representatives[barcode]
            markets,_=market_parse(row.get('markets_declared',''))
            valid_cat=tags_ok(row.get('categories_tags',''))
            valid_ing=bool(row.get('ingredients_text','').strip()) or tags_ok(row.get('ingredients_tags',''))
            name=bool(row.get('product_name','').strip())
            product={k:row.get(k,'') for k in prod_cols if k in row}
            product.update({'barcode':barcode,'selected_source_row':source_row,
                'number_of_concept_matches':product_occur[barcode],
                'number_of_distinct_concepts':len(multiple[barcode]),
                'concept_ids_candidate':'|'.join(sorted(multiple[barcode])),
                'has_valid_categories':int(valid_cat),
                'has_ingredient_metadata':int(valid_ing),
                'has_declared_market':int(bool(markets)),
                'strict_food_knowledge_candidate':int(name and valid_cat and valid_ing and bool(markets)),
                'barcode_metadata_variation':int(barcode in conflicts)})
            pw.writerow(product)

    with concepts_path.open('x',encoding='utf-8',newline='') as cf:
        cw=csv.DictWriter(cf,fieldnames=['provisional_concept_id','concept_label','candidate_links','validation_status'])
        cw.writeheader()
        for concept in sorted(byconcept):
            cw.writerow({'provisional_concept_id':concept,'concept_label':concept_labels.get(concept,''),
                'candidate_links':byconcept[concept],'validation_status':'UNMAPPED_TO_APPROVED_V4'})

    contents={p.name:sha256_file(p) for p in (links_path,reviews_path,products_path,concepts_path)}
    qa={
      'version':VERSION,'created_utc':datetime.now(timezone.utc).isoformat(),
      'status':'DESCRIPTIVE_CANDIDATES_NOT_SEMANTIC_OR_TRAINING_APPROVED',
      'input_path':str(path),'input_sha256':inp_sha,'input_rows':totals['rows'],
      'output_counts':{'product_concept_link_candidates':totals['rows'],
         'unique_barcodes':len(representatives),
         'provisional_concepts':len(byconcept),
         'links_with_qa_flags':totals['links_with_qa_flags'],
         'strict_complete_link_candidates':totals['strict_complete_link_candidates'],
         'original_complete_link_flags':totals['original_complete_flags'],
         'barcodes_with_multiple_concepts':sum(len(v)>1 for v in multiple.values()),
         'barcodes_with_metadata_variations':len(conflicts)},
      'link_evidence':dict(by_evidence),
      'original_link_review_status':dict(bystatus),
      'qa_flag_counts':dict(byflags),
      'links_per_concept':dict(sorted(byconcept.items())),
      'links_per_declared_market':dict(sorted(bymarket.items())),
      'output_sha256':contents,
      'warnings':[
       'OFF records and food labels are descriptive, NOT historical demand or launch events.',
       'Source product_country/market fields are declarations, not measured local sales.',
       'Product-concept links are candidate textual matches, not accepted ground truth.',
       'Product barcodes preserve leading zeroes; duplicate barcodes across concepts are NOT duplicate concept-product links.',
       'Product row selected as representative; metadata conflicts kept in source rows and flagged, never silently resolved.',
       'Token en:null/en:undefined is not a valid category; original completeness flag not trusted.',
       'No claims of independent rights verification; original ODbL obligations must be respected.',
       'No data deleted, input untouched, no Git, no model training.'
      ],
      'path':str(run)
    }
    with qa_path.open('x',encoding='utf-8') as q:
        json.dump(qa,q,ensure_ascii=False,indent=2)
    print('=== SILLAGE OFF CLEAN V1 ===')
    print('RUN:',run)
    print('LINKS:',totals['rows'],'| UNIQUE BARCODES:',len(representatives),'| CONCEPTS PROVISIONNELS:',len(byconcept))
    print('ORIGINAL COMPLETE:',totals['original_complete_flags'],'| STRICT COMPLETE:',totals['strict_complete_link_candidates'])
    print('NAME_OR_CATEGORY_ONLY:',by_evidence['NAME_OR_CATEGORY_CANDIDATE'])
    print('BARCODES MULTICONCEPT:',sum(len(v)>1 for v in multiple.values()),'| BARCODE METADATA VARIATIONS:',len(conflicts))
    print('MARKET LINKS:',dict(sorted(bymarket.items())))
    print('FLAGS:',dict(byflags))
    print('QA:',qa_path)
    print('ORIGINAUX INTACTS — AUCUN GIT — AUCUN ENTRAINEMENT')
    return 0

if __name__=='__main__':
    raise SystemExit(main())

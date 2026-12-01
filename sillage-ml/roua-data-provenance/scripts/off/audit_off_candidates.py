#!/usr/bin/env python3
"""SILLAGE OFF quality audit — READ ONLY. Python 3.12 standard library.

Does not transform or approve product matches, does not touch historical SILLAGE data.
Usage:
 python audit_off_candidates.py --products path/off_product_candidates.csv --relations path/off_ingredient_cooccurrence.csv --out path/audit_output
"""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

BAD_CATEGORIES = {'', 'null', 'undefined', 'unknown', 'en:null', 'en:undefined', 'en:unknown', 'en:uncategorized', 'en:uncategorised'}
PILOT_MARKETS = ('FR','US','JP','KR','AE')


def read_csv(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f)


def to_int(v):
    try: return int(v)
    except (TypeError, ValueError): return 0


def is_placeholder_cat(v):
    return (v or '').strip().lower() in BAD_CATEGORIES


def sample_rank(row):
    # Deterministic per candidate, stable independent of CSV row order
    raw = f"{row.get('candidate_id','')}|{row.get('barcode','')}|{row.get('concept_id','')}".encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--products',required=True,type=Path)
    parser.add_argument('--relations',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    if not args.products.is_file(): parser.error('Product input not found')
    args.out.mkdir(parents=True, exist_ok=True)

    barcode_concepts = collections.defaultdict(set)
    for r in read_csv(args.products):
        barcode=r.get('barcode','').strip()
        if barcode: barcode_concepts[barcode].add(r.get('concept_id','').strip())

    concepts = collections.defaultdict(collections.Counter)
    counts = collections.Counter()
    markets=collections.Counter()
    match_fields=collections.Counter()
    sample_buckets=collections.defaultdict(list)
    column_check={'candidate_id','concept_id','concept_label','barcode','product_name','ingredients_text','ingredients_tags','categories_tags','markets_declared','match_fields','complete_for_food_knowledge'}
    checked=False
    for r in read_csv(args.products):
        if not checked:
            missing=column_check.difference(r.keys())
            if missing: parser.error(f'Missing columns: {sorted(missing)}')
            checked=True
        counts['candidate_product_concept_matches']+=1
        c=r['concept_label'];bucket=concepts[c];bucket['matches']+=1
        fields=set(filter(None,r['match_fields'].split('|')))
        ingredient_match=('ingredients_tags' in fields or 'ingredients_text' in fields)
        complete=(r.get('complete_for_food_knowledge')=='1')
        badcat=is_placeholder_cat(r.get('categories_tags'))
        name_or_cat_only=not ingredient_match
        hasmarket=bool(r.get('markets_declared','').strip())
        multiple=(len(barcode_concepts[r['barcode']])>1) if r['barcode'] else False
        if ingredient_match: counts['ingredient_match']+=1;bucket['ingredient_match']+=1
        if name_or_cat_only: counts['name_or_category_only_match']+=1;bucket['name_or_category_only_match']+=1
        if complete: counts['reported_complete']+=1;bucket['reported_complete']+=1
        if complete and badcat: counts['complete_with_placeholder_category']+=1;bucket['complete_with_placeholder_category']+=1
        if complete and not badcat: counts['complete_without_placeholder_category']+=1;bucket['complete_without_placeholder_category']+=1
        if complete and not badcat and ingredient_match: counts['complete_with_ingredient_evidence_and_nonplaceholder_category']+=1;bucket['complete_with_ingredient_evidence_and_nonplaceholder_category']+=1
        if not hasmarket: counts['without_pilot_market']+=1;bucket['without_pilot_market']+=1
        if multiple:counts['rows_for_multiconcept_barcodes']+=1;bucket['rows_for_multiconcept_barcodes']+=1
        for m in filter(None,r.get('markets_declared','').split('|')):
            if m in PILOT_MARKETS:markets[m]+=1;bucket['market_'+m]+=1
        match_fields[r['match_fields']]+=1
        conditions=[]
        if name_or_cat_only:conditions.append('NAME_OR_CATEGORY_ONLY')
        if complete and badcat:conditions.append('COMPLETE_BUT_CATEGORY_PLACEHOLDER')
        if not hasmarket:conditions.append('NO_PILOT_MARKET')
        if multiple:conditions.append('MULTI_CONCEPT_BARCODE')
        if complete and not badcat and ingredient_match:conditions.append('STRONGER_STRUCTURAL_CANDIDATE')
        for issue in conditions:
            key=(c,issue)
            rank=sample_rank(r)
            vals=sample_buckets[key]
            entry=(rank,{k:r.get(k,'') for k in ['candidate_id','concept_id','concept_label','barcode','product_name','brands','ingredients_text','categories_tags','countries_tags','markets_declared','match_fields','match_review_status','complete_for_food_knowledge','source_url']})
            # fixed-size smallest hash sample; bounded memory even for very large datasets
            if len(vals)<4: vals.append(entry); vals.sort(key=lambda x:x[0],reverse=True)
            elif rank<vals[0][0]: vals[0]=entry;vals.sort(key=lambda x:x[0],reverse=True)

    counts['unique_barcodes']=len(barcode_concepts)
    counts['barcodes_linked_to_multiple_concepts']=sum(len(v)>1 for v in barcode_concepts.values())
    counts['concepts']=len(concepts)
    relations={}
    if args.relations and args.relations.is_file():
        rcounts=collections.Counter();selfrefs=0;gen=0
        for r in read_csv(args.relations):
            rcounts[r['concept_id']]+=1
            tag=r['ingredient_tag'].strip().lower()
            label=r['concept_id'].removeprefix('TMP_').lower().replace('_','-')
            if tag==f'en:{label}': selfrefs+=1
            if tag in {'en:water','en:salt','en:sugar','en:added-sugar','en:vegetable','en:plant','en:fruit','en:disaccharide','en:flour','en:oil-and-fat'}:gen+=1
        relations={'rows':sum(rcounts.values()),'self_tag_exact_matches':selfrefs,'selected_generic_taxonomy_rows':gen,'by_concept':dict(rcounts)}

    total=counts['candidate_product_concept_matches'] or 1
    report={
        'status':'AUDITED_NOT_VALIDATED',
        'source_files':{'products':str(args.products),'relations':str(args.relations) if args.relations else None},
        'unit_warning':'A candidate row is a barcode–concept link, NOT an independently verified product, sale, time point, or trend.',
        'counts':dict(counts),
        'shares':{'name_or_category_only':round(counts['name_or_category_only_match']/total,5),
                  'reported_complete':round(counts['reported_complete']/total,5),
                  'structural_stronger_not_truth_validated':round(counts['complete_with_ingredient_evidence_and_nonplaceholder_category']/total,5),
                  'without_pilot_market':round(counts['without_pilot_market']/total,5)},
        'markets':dict(markets),
        'match_field_combinations':dict(match_fields),
        'relations':relations,
        'limitations':[
            'Only simple structural validations performed; no independent ingredient/semantic truth review.',
            'Ingredient tags are hierarchical; co-occurrence is NOT a taste pairing or purchasing signal.',
            'One product may match multiple concepts and multiple markets; totals should not be summed as unique products.',
            'Market tags are self-reported sale locations, not sales or demand.',
            'Existing OFF export snapshot is not a historical time series; never add as M3 observations.',
            'No assessment of OFF licensing compatibility with proprietary Givaudan datasets.',
            'No actual 530-concept registry was provided or validated for this analysis.',
        ]
    }
    with (args.out/'audit_summary.json').open('w',encoding='utf-8') as f:json.dump(report,f,indent=2,ensure_ascii=False)
    cfields=['concept','matches','ingredient_match','name_or_category_only_match','reported_complete','complete_with_placeholder_category','complete_without_placeholder_category','complete_with_ingredient_evidence_and_nonplaceholder_category','without_pilot_market','rows_for_multiconcept_barcodes']
    with (args.out/'concept_quality.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=cfields);w.writeheader()
        for c,x in sorted(concepts.items(),key=lambda e:(-e[1]['matches'],e[0])):
            w.writerow({'concept':c,**{k:x[k] for k in cfields[1:]}})
    with (args.out/'market_coverage.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['market','candidate_product_concept_rows_with_declared_market'])
        for m in PILOT_MARKETS:w.writerow([m,markets[m]])
    reviewfields=['review_issue','candidate_id','concept_id','concept_label','barcode','product_name','brands','ingredients_text','categories_tags','countries_tags','markets_declared','match_fields','match_review_status','complete_for_food_knowledge','source_url']
    samples=[]
    for (c,issue),vals in sorted(sample_buckets.items()):
        for _,item in vals:samples.append({'review_issue':issue,**item})
    with (args.out/'manual_review_sample.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=reviewfields,extrasaction='ignore');w.writeheader();w.writerows(samples)
    print(json.dumps({'status':'AUDIT_COMPLETE','output':str(args.out),'n_candidates':total,'unique_barcodes':counts['unique_barcodes'],'reported_complete':counts['reported_complete'],'stronger_structural_candidates':counts['complete_with_ingredient_evidence_and_nonplaceholder_category'],'manual_review_rows':len(samples)},indent=2))

if __name__=='__main__':main()

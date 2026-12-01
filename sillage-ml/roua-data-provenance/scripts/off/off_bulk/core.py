"""SILLAGE: non-destructive OFF bulk processing, no network needed for extraction.

Input: OFF official tab-separated export (.csv or .csv.gz).
Output: candidate products, declared-country coverage, QA; never an ML history.
Python 3.12 stdlib only.
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

EXPORT_URL = 'https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz'
LICENSE = 'ODbL-1.0 (Open Food Facts; attribution and share-alike subject to review)'
MARKETS = {
    'en:france': 'FR',
    'en:united-states': 'US',
    'en:united-states-of-america': 'US',
    'en:japan': 'JP',
    'en:south-korea': 'KR',
    'en:republic-of-korea': 'KR',
    'en:united-arab-emirates': 'AE',
}
OUTPUT_COLUMNS = [
    'candidate_id', 'concept_id', 'concept_label', 'barcode', 'product_name', 'brands',
    'ingredients_text', 'ingredients_tags', 'categories_tags', 'countries_tags',
    'markets_declared', 'market_basis', 'matched_term', 'match_fields',
    'match_review_status', 'has_name', 'has_ingredients', 'has_categories',
    'has_country', 'complete_for_food_knowledge', 'created_datetime_off_record',
    'last_modified_datetime_off_record', 'snapshot_sha256', 'snapshot_collected_at_utc',
    'source_url', 'source_license', 'temporal_warning'
]


def norm(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s or '').casefold())
                   if not unicodedata.combining(c))


def safe_cell(v: str) -> str:
    """Prevent CSV formula execution when opened with a spreadsheet app."""
    s = str(v or '')
    return "'" + s if s.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else s


def load_registry(path: Path) -> tuple[list[dict], re.Pattern, dict[str, list[str]]]:
    concepts = []
    term_map: dict[str, list[str]] = collections.defaultdict(list)
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {'concept_id', 'label'}.issubset(reader.fieldnames):
            raise ValueError('Registry requires concept_id,label columns')
        for row in reader:
            cid, label = (row.get('concept_id') or '').strip(), (row.get('label') or '').strip()
            if not cid or not label:
                continue
            # Aliases: explicit pipe-separated aliases; no automatic ambiguous translations.
            terms = [label]
            if (row.get('off_search_term') or '').strip():
                terms.append(row['off_search_term'])
            terms.extend((row.get('aliases') or '').split('|'))
            terms = [norm(t.strip()) for t in terms if t.strip()]
            for t in set(terms):
                if len(t) >= 3 and cid not in term_map[t]:
                    term_map[t].append(cid)
            concepts.append({'concept_id': cid, 'label': label})
    if not term_map:
        raise ValueError('No usable search expressions in registry')
    # One regex per data row instead of O(concepts) repeated searches.
    terms_sorted = sorted(term_map, key=lambda x: (-len(x), x))
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(x) for x in terms_sorted) + r')(?!\w)', re.UNICODE)
    return concepts, pattern, term_map


def markets_from_tags(raw: str) -> list[str]:
    return sorted({MARKETS[t.strip().lower()] for t in (raw or '').split(',')
                   if t.strip().lower() in MARKETS})


def open_export(path: Path):
    if path.suffix.lower() == '.gz':
        return gzip.open(path, 'rt', encoding='utf-8-sig', errors='replace', newline='')
    return path.open('r', encoding='utf-8-sig', errors='replace', newline='')


def get_snapshot_sha(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def parse_off_date(row: dict, stem: str) -> str:
    text = (row.get(stem + '_datetime') or '').strip()
    if text and re.match(r'^\d{4}-\d\d-\d\d', text):
        return text
    t = (row.get(stem + '_t') or '').strip()
    if t.isdigit():
        try:
            return dt.datetime.fromtimestamp(int(t), tz=dt.timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            pass
    return ''


def extract(input_path: str | Path, registry_path: str | Path, out_dir: str | Path,
            max_rows: int = 0, no_hash: bool = False) -> dict:
    src, out = Path(input_path).resolve(), Path(out_dir).resolve()
    if not src.is_file() or src.stat().st_size < 10:
        raise FileNotFoundError(f'No valid OFF export: {src}')
    # Keep the original export independent of processing outputs.
    if out == src.parent or out in src.parents:
        raise ValueError('Use a separate output directory for derived files')
    if any(out.iterdir()) if out.exists() else False:
        raise FileExistsError(f'Output folder is not empty (never overwrite): {out}')
    out.mkdir(parents=True, exist_ok=True)
    concepts, pat, term_map = load_registry(Path(registry_path))
    concept_labels = {x['concept_id']: x['label'] for x in concepts}
    snapshot_sha = get_snapshot_sha(src) if not no_hash else 'NOT_COMPUTED_TEST_ONLY'
    input_bytes = src.stat().st_size
    total = hits = duplicates = malformed = complete = unknown_geo = 0
    count_by_concept = collections.Counter()
    count_by_market = collections.Counter()
    count_by_field = collections.Counter()
    last_modified_max = ''
    download_manifest = src.with_suffix(src.suffix + '.download.json')
    if download_manifest.is_file():
        try:
            collected = json.loads(download_manifest.read_text(encoding='utf-8')).get('collected_at_utc', '')
        except (json.JSONDecodeError, OSError):
            collected = ''
    else:
        collected = ''
    db = sqlite3.connect(out / 'dedup_keys.sqlite')
    try:
        db.execute('PRAGMA journal_mode=OFF')
        db.execute('CREATE TABLE seen (k TEXT PRIMARY KEY) WITHOUT ROWID')
        with open_export(src) as stream, (out / 'off_product_candidates.csv').open('w', encoding='utf-8-sig', newline='') as fh:
            csv.field_size_limit(16_000_000)
            reader = csv.DictReader(stream, delimiter='\t')
            fields = set(reader.fieldnames or [])
            for mandatory in ('code', 'product_name'):
                if mandatory not in fields:
                    raise ValueError(f'Unexpected OFF export: missing {mandatory}; first fields: {list(reader.fieldnames or [])[:20]}')
            writer = csv.DictWriter(fh, fieldnames=OUTPUT_COLUMNS, extrasaction='ignore')
            writer.writeheader()
            for row in reader:
                total += 1
                if max_rows and total > max_rows:
                    total -= 1
                    break
                code = (row.get('code') or '').strip()
                if not code.isdigit():
                    malformed += 1
                    continue
                # For each field: preserve matching evidence, don't claim it is verified.
                source_fields = ['product_name', 'ingredients_text', 'ingredients_tags', 'categories_tags']
                by_concept = collections.defaultdict(lambda: {'terms': set(), 'fields': set()})
                for field in source_fields:
                    v = norm(row.get(field) or '')
                    if not v:
                        continue
                    # Tag lists have e.g. en:green-tea. Convert separators to whitespace.
                    if field.endswith('_tags'):
                        v = v.replace('-', ' ').replace('_', ' ')
                    for m in pat.finditer(v):
                        for cid in term_map.get(m.group(), []):
                            by_concept[cid]['terms'].add(m.group())
                            by_concept[cid]['fields'].add(field)
                if not by_concept:
                    continue
                country_raw = (row.get('countries_tags') or '').strip()
                matches_markets = markets_from_tags(country_raw)
                ingredients = (row.get('ingredients_text') or '').strip()
                ingredients_tags = (row.get('ingredients_tags') or '').strip()
                categories = (row.get('categories_tags') or '').strip()
                name = (row.get('product_name') or '').strip()
                modified = parse_off_date(row, 'last_modified')
                created = parse_off_date(row, 'created')
                last_modified_max = max(last_modified_max, modified)
                for cid, evidence in sorted(by_concept.items()):
                    key = cid + ':' + code
                    try:
                        db.execute('INSERT INTO seen VALUES (?)', (key,))
                    except sqlite3.IntegrityError:
                        duplicates += 1
                        continue
                    has_ing = bool(ingredients or ingredients_tags)
                    has_cat = bool(categories)
                    good = bool(name and has_ing and has_cat and matches_markets)
                    if good: complete += 1
                    if not matches_markets: unknown_geo += 1
                    matched_fields = sorted(evidence['fields'])
                    primary = ('ingredients_tags' in evidence['fields'] or 'ingredients_text' in evidence['fields'])
                    quality = 'CANDIDATE_INGREDIENT_MATCH_TO_REVIEW' if primary else 'CANDIDATE_NAME_OR_CATEGORY_ONLY_REVIEW'
                    item = {
                        'candidate_id': 'OFF_'+hashlib.sha256(key.encode('utf-8')).hexdigest()[:20],
                        'concept_id': cid, 'concept_label': concept_labels[cid], 'barcode': code,
                        'product_name': safe_cell(name[:500]), 'brands': safe_cell((row.get('brands') or '')[:300]),
                        'ingredients_text': safe_cell(ingredients[:2000]), 'ingredients_tags': safe_cell(ingredients_tags[:2000]),
                        'categories_tags': safe_cell(categories[:1000]), 'countries_tags': safe_cell(country_raw[:1000]),
                        'markets_declared': '|'.join(matches_markets),
                        'market_basis': 'product_declared_sales_countries' if matches_markets else 'unknown',
                        'matched_term': '|'.join(sorted(evidence['terms'])), 'match_fields': '|'.join(matched_fields),
                        'match_review_status': quality, 'has_name': int(bool(name)),
                        'has_ingredients': int(has_ing), 'has_categories': int(has_cat),
                        'has_country': int(bool(matches_markets)), 'complete_for_food_knowledge': int(good),
                        'created_datetime_off_record': created, 'last_modified_datetime_off_record': modified,
                        'snapshot_sha256': snapshot_sha, 'snapshot_collected_at_utc': collected,
                        'source_url': 'https://world.openfoodfacts.org/product/' + code,
                        'source_license': 'ODbL-1.0',
                        'temporal_warning': 'CURRENT_EXPORT_NOT_HISTORICAL_MARKET_SERIES'
                    }
                    writer.writerow(item)
                    hits += 1
                    count_by_concept[cid] += 1
                    for field in matched_fields:
                        count_by_field[field] += 1
                    for market in matches_markets:
                        count_by_market[(cid, market)] += 1
        db.commit()
    finally:
        db.close()
    with (out / 'coverage_concepts.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['concept_id', 'concept_label', 'matched_product_candidates'])
        for c in concepts:
            w.writerow([c['concept_id'], safe_cell(c['label']), count_by_concept[c['concept_id']]])
    with (out / 'coverage_markets.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['concept_id', 'market_id', 'products_with_declared_sales_country', 'warning'])
        for c in concepts:
            for market in ('FR', 'US', 'JP', 'KR', 'AE'):
                w.writerow([c['concept_id'], market, count_by_market[(c['concept_id'], market)],
                            'NOT sales, demand, market share or time series'])
    # Avoid stale-dump claims: actual most recent product timestamp is only a weak freshness signal.
    freshness_flag = 'NOT_VERIFIED'
    if last_modified_max:
        try:
            newest = dt.datetime.fromisoformat(last_modified_max.replace('Z', '+00:00'))
            if newest.tzinfo is None:
                newest = newest.replace(tzinfo=dt.timezone.utc)
            freshness_flag = ('POSSIBLY_STALE_EXPORT_REVIEW' if
                              (dt.datetime.now(dt.timezone.utc) - newest).days > 60 else
                              'LATEST_RECORD_RECENT_BUT_EXPORT_FRESHNESS_UNVERIFIED')
        except ValueError:
            freshness_flag = 'TIMESTAMP_INVALID'
    qa = {
        'status': 'CANDIDATES_NEED_REVIEW', 'source': 'Open Food Facts official bulk export',
        'input_path': str(src), 'input_size_bytes': input_bytes, 'input_sha256': snapshot_sha,
        'source_license': LICENSE, 'registry_path': str(Path(registry_path).resolve()),
        'registry_concepts': len(concepts), 'raw_product_rows_scanned': total,
        'candidate_product_concept_matches': hits, 'candidate_complete_core_fields': complete,
        'candidate_missing_declared_pilot_market': unknown_geo,
        'duplicate_barcode_concept_rows_skipped': duplicates, 'invalid_codes_skipped': malformed,
        'matched_field_counts': dict(count_by_field), 'max_product_last_modified': last_modified_max,
        'dump_freshness_review': freshness_flag, 'limited_scan': bool(max_rows),
        'download_collected_at_utc': collected or 'UNKNOWN',
        'warnings': [
            'OFF is a snapshot of a community-maintained product catalog, NOT sales or historical demand.',
            'Matched products are candidate links, not verified concepts or trends.',
            'Country tags show declared sale locations, not sales volumes or product launches.',
            'OFF entry dates are not initial commercial launch dates.',
            'Do not treat candidate product rows as independent monthly M3 observations.',
            'ODbL attribution/share-alike needs legal review before combining with proprietary data.',
            'A candidate labeled complete refers only to NONNULL fields, not factual correctness.',
            'CSV dump freshness must be independently checked: there was a known 2026 export issue.',
            'Original V1/V2/M3 outputs were not modified.'
        ]
    }
    (out / 'qa_summary.json').write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding='utf-8')
    return qa

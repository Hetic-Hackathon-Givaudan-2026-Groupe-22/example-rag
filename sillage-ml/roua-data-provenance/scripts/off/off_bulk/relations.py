"""Build auditable co-occurrence graph from OFF product candidate tags.

Edges mean two ingredients are declared on the same product, NOT market trends
or consumer preference. Never invent product timestamps or country from labels.
"""
import collections
import csv
import json
from pathlib import Path
import sqlite3
from .core import safe_cell


def relations(input_csv: str | Path, out_dir: str | Path, minimum: int = 3, per_concept: int = 250) -> dict:
    src, out = Path(input_csv), Path(out_dir)
    if not src.is_file():
        raise FileNotFoundError(src)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f'Output must be empty: {out}')
    out.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(out / 'relations_aggregation.sqlite')
    try:
        db.execute('CREATE TABLE relations (concept TEXT, ingredient_tag TEXT, n INTEGER, PRIMARY KEY (concept, ingredient_tag)) WITHOUT ROWID')
        input_products = input_products_with_tags = 0
        with src.open('r', encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                input_products += 1
                cid = row.get('concept_id', '')
                raw = row.get('ingredients_tags', '')
                tags = {t.strip().lower() for t in raw.split(',') if t.strip().startswith('en:')}
                if not tags or not cid:
                    continue
                input_products_with_tags += 1
                for tag in tags:
                    db.execute('INSERT INTO relations VALUES (?,?,1) ON CONFLICT(concept, ingredient_tag) DO UPDATE SET n=n+1', (cid, tag))
        db.commit()
        n = 0
        with (out / 'off_ingredient_cooccurrence.csv').open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(['concept_id', 'ingredient_tag', 'products_cooccurring', 'meaning', 'source'])
            concepts = [x[0] for x in db.execute('SELECT DISTINCT concept FROM relations ORDER BY concept')]
            for cid in concepts:
                for tag, freq in db.execute('SELECT ingredient_tag, n FROM relations WHERE concept=? AND n>=? ORDER BY n DESC, ingredient_tag ASC LIMIT ?', (cid, minimum, per_concept)):
                    w.writerow([cid, safe_cell(tag), freq, 'Ingredient appears on same product as candidate concept; NOT flavor preference', 'Open Food Facts (ODbL-1.0)'])
                    n += 1
    finally:
        db.close()
    qa = {'status': 'DESCRIPTIVE_ONLY', 'input_candidate_rows': input_products, 'rows_with_ingredient_tags': input_products_with_tags, 'relations_exported': n,
          'min_product_cooccurrence': minimum, 'max_relations_per_concept': per_concept,
          'warnings': ['Same-product co-occurrence is NOT flavor pairing quality or popularity', 'Only en: ingredient tags are counted', 'No trend label or market demand is created', 'Check ODbL attribution and share-alike obligations']}
    (out / 'relations_quality.json').write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding='utf-8')
    return qa

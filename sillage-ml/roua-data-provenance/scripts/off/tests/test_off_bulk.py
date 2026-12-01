import csv
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from off_bulk.core import norm, markets_from_tags, load_registry, extract


class OFFBulkTests(unittest.TestCase):
    def fixture(self, root: Path, gz: bool = False):
        reg = root / 'registry.csv'
        reg.write_text('concept_id,label,off_search_term,aliases\nC_MATCHA,Matcha,matcha,thé matcha\nC_YUZU,Yuzu,yuzu,\n', encoding='utf-8')
        raw = root / ('off.csv.gz' if gz else 'off.csv')
        write = gzip.open if gz else open
        with write(raw, 'wt', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, ['code','product_name','ingredients_text','ingredients_tags','categories_tags','countries_tags','created_datetime','last_modified_datetime'], delimiter='\t')
            w.writeheader()
            w.writerow({'code':'12345678','product_name':'Matcha biscuits','ingredients_text':'Flour, matcha, sugar','ingredients_tags':'en:matcha,en:sugar','categories_tags':'en:biscuits','countries_tags':'en:france,en:japan','last_modified_datetime':'2026-11-19T00:00:00Z'})
            w.writerow({'code':'22222222','product_name':'Yuzu drink','ingredients_text':'Yuzu juice','categories_tags':'en:beverages','countries_tags':'en:united-states','last_modified_datetime':'2026-11-20T00:00:00Z'})
            w.writerow({'code':'33333333','product_name':'Cube sugar','ingredients_text':'sugar','categories_tags':'en:sweeteners','countries_tags':'en:france'})
            w.writerow({'code':'12345678','product_name':'Matcha biscuits','ingredients_text':'matcha','categories_tags':'en:biscuits','countries_tags':'en:france'})
        return raw, reg

    def test_normalization(self):
        self.assertEqual(norm('THÉ Matcha'), 'the matcha')

    def test_country_not_inferred(self):
        self.assertEqual(markets_from_tags('en:france,en:japan'), ['FR','JP'])
        self.assertEqual(markets_from_tags('en:french,en:korean'), [])

    def test_match_without_substring(self):
        with TemporaryDirectory() as t:
            r, reg = self.fixture(Path(t))
            qa = extract(r, reg, Path(t) / 'clean')
            self.assertEqual(qa['candidate_product_concept_matches'], 2)
            self.assertEqual(qa['duplicate_barcode_concept_rows_skipped'], 1)
            self.assertEqual(qa['raw_product_rows_scanned'], 4)
            self.assertEqual(qa['candidate_complete_core_fields'], 2)
            with (Path(t) / 'clean' / 'off_product_candidates.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
                self.assertEqual(rows[0]['markets_declared'], 'FR|JP')
                self.assertEqual(rows[1]['markets_declared'], 'US')
                self.assertTrue(all(x['temporal_warning'] for x in rows))

    def test_gzip_input(self):
        with TemporaryDirectory() as t:
            raw, reg = self.fixture(Path(t), True)
            qa = extract(raw, reg, Path(t) / 'clean')
            self.assertEqual(qa['candidate_product_concept_matches'], 2)
            self.assertNotEqual(qa['input_sha256'], '')

    def test_never_overwrite(self):
        with TemporaryDirectory() as t:
            raw, reg = self.fixture(Path(t))
            out = Path(t) / 'clean'
            extract(raw, reg, out)
            with self.assertRaises(FileExistsError):
                extract(raw, reg, out)

    def test_wrong_export_fails(self):
        with TemporaryDirectory() as t:
            t=Path(t); reg=t/'registry.csv';reg.write_text('concept_id,label\nC,Xyz\n',encoding='utf-8')
            wrong=t/'bad.csv';wrong.write_text('foo\tbar\na\tb\n',encoding='utf-8')
            with self.assertRaises(ValueError):
                extract(wrong, reg, t/'out')
            # Windows must be able to move the DB after a failed extraction.
            # A SQLite handle leaked from extract would raise WinError 32.
            sqlite_db = t / 'out' / 'dedup_keys.sqlite'
            self.assertTrue(sqlite_db.is_file())
            sqlite_db.rename(t / 'out' / 'closed_sqlite.sqlite')

if __name__ == '__main__':
    unittest.main()

class RelationsTests(unittest.TestCase):
    def test_bad_relations_input_closes_sqlite(self):
        from off_bulk.relations import relations
        with TemporaryDirectory() as d:
            d = Path(d)
            src = d / 'bad_utf8.csv'
            src.write_bytes(b'concept_id,ingredients_tags\n' + b'\xff\xff\xff')
            with self.assertRaises(UnicodeDecodeError):
                relations(src, d / 'out')
            db_file = d / 'out' / 'relations_aggregation.sqlite'
            self.assertTrue(db_file.is_file())
            db_file.rename(d / 'out' / 'closed_relations.sqlite')

    def test_relations_tags(self):
        from off_bulk.relations import relations
        with TemporaryDirectory() as d:
            d = Path(d)
            src = d / 'candidates.csv'
            with src.open('w', encoding='utf-8', newline='') as f:
                w = csv.DictWriter(f, fieldnames=['concept_id', 'ingredients_tags'])
                w.writeheader()
                w.writerow({'concept_id':'YUZU','ingredients_tags':'en:yuzu,en:water,en:ginger'})
                w.writerow({'concept_id':'YUZU','ingredients_tags':'en:yuzu,en:water'})
            qa = relations(src, d/'out', minimum=2)
            self.assertEqual(qa['relations_exported'], 2)

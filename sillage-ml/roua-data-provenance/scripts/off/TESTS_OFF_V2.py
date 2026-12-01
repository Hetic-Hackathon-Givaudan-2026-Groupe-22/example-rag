#!/usr/bin/env python3
"""Read-only regression checks for SILLAGE OFF flavor evidence V2."""
import sqlite3,sys
from pathlib import Path
base=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent/'SILLAGE_OFF_FLAVOR_EVIDENCE_V2'
db=base/'sillage_off_flavor_evidence_v2.sqlite'
con=sqlite3.connect(f'file:{db.as_posix()}?mode=ro',uri=True)
checks={
 'integrity':con.execute('pragma integrity_check').fetchone()[0]=='ok',
 'foreign_keys':not con.execute('pragma foreign_key_check').fetchone(),
 '63_374_products':con.execute('select count(*) from off_products').fetchone()[0]==63374,
 '65_150_pilot_links_preserved':con.execute('select count(*) from off_legacy_pilot_links').fetchone()[0]==65150,
 'zero_orphan_links':con.execute('select count(*) from flavor_product_links l left join off_products p using(barcode) where p.barcode is null').fetchone()[0]==0,
 'no_inferred_countries':con.execute('select count(*) from off_declared_markets where country_iso2 not in (\'FR\',\'US\',\'JP\',\'KR\',\'AE\')').fetchone()[0]==0,
 'matcha_detected_in_names':con.execute("select count(*) from flavor_mentions where concept_id='FLV_MATCHA' and source_field='product_name'").fetchone()[0]>0,
 'pistachio_chocolate_pair_detected':con.execute("select count(*) from flavor_associations where concept_id_a='FLV_CHOCOLATE' and concept_id_b='FLV_PISTACHIO'").fetchone()[0]>0,
 'no_approved_v4_invented':con.execute('select count(*) from flavor_concepts where approved_v4=1').fetchone()[0]==0,
}
for k,v in checks.items():print(('OK' if v else 'FAIL'),k)
assert all(checks.values())
print('PASS: source integrity and flavor-pair regression checks')

#!/usr/bin/env python3
# SILLAGE Data Master — Coverage audit V1 (2026-11-30)
# Read-only on the SQLite master; new, versioned outputs only.
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

MARKETS = ('FR', 'US', 'JP', 'KR', 'AE')


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def month_iterator(start, end):
    year, month = map(int, start[:7].split('-'))
    end_year, end_month = map(int, end[:7].split('-'))
    while (year, month) <= (end_year, end_month):
        yield f'{year:04d}-{month:02d}-01'
        month += 1
        if month == 13:
            year += 1
            month = 1


def write_csv(path, fieldnames, records):
    with path.open('x', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(records)


def scalar(con, query):
    return con.execute(query).fetchone()[0]


def audit(db_path: Path, out_base: Path):
    if not db_path.is_file():
        raise SystemExit(f'Fichier SQLite introuvable : {db_path}')
    db_hash = sha256(db_path)
    con = sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    try:
        integrity = scalar(con, 'PRAGMA integrity_check')
        if integrity != 'ok':
            raise RuntimeError(f'SQLite integrity_check: {integrity}')
        required = {'google_trends', 'wikimedia', 'off_concepts', 'concept_registry', 'concept_crosswalk_review', 'off_products', 'off_concept_links', 'japan_caa', 'japan_mext'}
        found = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if missing := required - found:
            raise RuntimeError(f'Tables absentes : {sorted(missing)}')
        timeline = con.execute('SELECT MIN(period_start), MAX(period_start) FROM google_trends').fetchone()
        start, end = timeline
        if not start or not end:
            raise RuntimeError('Historique Google Trends vide')
        expected_months = list(month_iterator(start, end))
        all_topics = [r[0] for r in con.execute('SELECT DISTINCT topic_id FROM google_trends ORDER BY topic_id')]
        # The actual observations are measured in the five pilot markets; the audit must never synthesize values.
        observed_pairs = {}
        for record in con.execute('''
            SELECT topic_id, country_iso2, COUNT(*) n, COUNT(DISTINCT period_start) distinct_months,
                   MIN(period_start) first_month, MAX(period_start) last_month,
                   COUNT(DISTINCT normalization_scope_id) normalization_scopes,
                   SUM(CASE WHEN partition_status='CENSORED_LT_1_REVIEW' THEN 1 ELSE 0 END) censored_count
            FROM google_trends GROUP BY topic_id, country_iso2
        '''):
            observed_pairs[(record['topic_id'], record['country_iso2'])] = dict(record)

        periods_by_pair = {}
        for topic, country, period in con.execute('SELECT topic_id,country_iso2,period_start FROM google_trends'):
            periods_by_pair.setdefault((topic,country), []).append(period)

        table = []
        missing_pairs = []
        duplicate_months = 0
        for topic in all_topics:
            for market in MARKETS:
                info = observed_pairs.get((topic,market))
                months = set(periods_by_pair.get((topic,market), []))
                missing_months = [m for m in expected_months if m not in months]
                duplicate_count = (info['n'] - info['distinct_months']) if info else 0
                duplicate_months += duplicate_count
                entry = {
                    'topic_id': topic,
                    'market_iso2': market,
                    'series_status': 'PRESENT' if info else 'ABSENT_SERIES',
                    'observation_count': info['n'] if info else 0,
                    'distinct_months': info['distinct_months'] if info else 0,
                    'expected_month_count': len(expected_months),
                    'missing_month_count': len(missing_months),
                    'missing_months': '|'.join(missing_months),
                    'duplicate_month_count': duplicate_count,
                    'censored_lt1_count': info['censored_count'] if info else 0,
                    'normalization_scope_count': info['normalization_scopes'] if info else 0,
                    'first_month': info['first_month'] if info else '',
                    'last_month': info['last_month'] if info else '',
                }
                table.append(entry)
                if not info:
                    missing_pairs.append({
                        'topic_id': topic, 'market_iso2': market,
                        'status': 'NOT_COLLECTED_IN_THIS_MASTER',
                        'target_period_start': start, 'target_period_end': end,
                        'priority': 'CHECK_QUERY_AVAILABILITY_AND_NORMALIZATION',
                    })

        by_market = []
        for market in MARKETS:
            rows = [t for t in table if t['market_iso2'] == market]
            by_market.append({
                'market_iso2': market,
                'series_present': sum(t['series_status'] == 'PRESENT' for t in rows),
                'series_absent': sum(t['series_status'] == 'ABSENT_SERIES' for t in rows),
                'observations': sum(t['observation_count'] for t in rows),
                'censored_lt1_count': sum(t['censored_lt1_count'] for t in rows),
            })

        crosswalk = [dict(r) for r in con.execute('SELECT * FROM concept_crosswalk_review ORDER BY off_provisional_id')]
        registry = [dict(r) for r in con.execute('SELECT * FROM concept_registry ORDER BY registry_key')]
        # Never auto-approve mappings. This is an editable *review worksheet*, not a modified crosswalk.
        concept_review = []
        for item in crosswalk:
            concept_review.append({
                'off_provisional_id': item['off_provisional_id'],
                'concept_label': item['concept_label'],
                'legacy_match_suggestion': item['legacy_match_suggestion'],
                'match_method': item['match_method'],
                'off_candidate_links': item['off_candidate_links'],
                'current_approval_status': item['approval_status'],
                'review_decision': '',
                'approved_canonical_id': '',
                'reviewer': '',
                'review_notes': '',
            })

        counts = {t: scalar(con, f'SELECT COUNT(*) FROM "{t}"') for t in sorted(required)}
        duplicate_off_links = scalar(con, '''SELECT COUNT(*) FROM (
            SELECT barcode, concept_id FROM off_concept_links GROUP BY barcode, concept_id HAVING COUNT(*) > 1
        )''')
        orphan_off_links = scalar(con, '''SELECT COUNT(*) FROM off_concept_links l LEFT JOIN off_products p
            ON p.barcode=l.barcode WHERE p.barcode IS NULL''')
        wiki_distribution = [dict(r) for r in con.execute('SELECT partition_status, COUNT(*) AS n FROM wikimedia GROUP BY 1 ORDER BY 1')]
        gt_distribution = [dict(r) for r in con.execute('SELECT partition_status, COUNT(*) AS n FROM google_trends GROUP BY 1 ORDER BY 1')]
        approved_v4 = sum(bool(x['approved_v4_id']) for x in registry)
        unreviewed_crosswalk = sum(x['approval_status'] != 'APPROVED' for x in crosswalk)

        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        out_dir = out_base / f'coverage_v1_{stamp}_{db_hash[:8]}'
        out_dir.mkdir(parents=True, exist_ok=False)
        write_csv(out_dir/'gt_coverage_150_pairs.csv', list(table[0]), table)
        write_csv(out_dir/'gt_absent_14_pairs.csv', list(missing_pairs[0]) if missing_pairs else ['topic_id','market_iso2','status','target_period_start','target_period_end','priority'], missing_pairs)
        write_csv(out_dir/'gt_coverage_by_market.csv', list(by_market[0]), by_market)
        write_csv(out_dir/'off_concept_crosswalk_review_TEMPLATE.csv', list(concept_review[0]), concept_review)
        report = {
            'status': 'AUDIT_ONLY_NOT_TRAINING_APPROVED',
            'db_input': str(db_path.resolve()), 'db_sha256': db_hash,
            'date_utc': datetime.now(timezone.utc).isoformat(), 'sqlite_integrity': integrity,
            'table_counts': counts,
            'google_trends': {
                'topics': len(all_topics), 'pilot_markets': MARKETS,
                'period_start': start, 'period_end': end,
                'expected_months_per_series': len(expected_months),
                'possible_pairs': len(table), 'present_pairs': len(observed_pairs),
                'absent_pairs': len(missing_pairs), 'duplicate_topic_market_month_rows': duplicate_months,
                'missing_months_within_present_series': sum(x['missing_month_count'] for x in table if x['series_status']=='PRESENT'),
                'partition_counts': gt_distribution, 'by_market': by_market,
            },
            'wikimedia': {'partition_counts': wiki_distribution, 'markets_inferred_from_languages': False},
            'concepts': {
                'registry_keys': len(registry), 'legacy_topics': sum(x['registry_type']=='legacy_topic' for x in registry),
                'off_provisional_ids': len(crosswalk), 'approved_v4_registry_ids': approved_v4,
                'provisional_crosswalks_needing_review': unreviewed_crosswalk,
                'suggested_exact_slug_matches': sum(bool(x['legacy_match_suggestion']) for x in crosswalk),
                'v4_530_candidates_source_found': False,
            },
            'off': {'duplicate_barcode_concept_links': duplicate_off_links, 'orphan_links': orphan_off_links},
            'rules': [
                'Read only on master database; no updates to historical source files.',
                'A missing GT series is an absent coverage entry, NOT a measured zero.',
                'Google Trends normalization scopes differ; compare only with defensible calibration.',
                'Wikimedia language projects do not imply consumer markets.',
                'Crosswalk suggestions remain unapproved; manual review is required.',
                'No Git, no model training, no new concept invented.',
            ],
        }
        (out_dir/'coverage_summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2),encoding='utf-8')
        md = f'''# SILLAGE — Audit de couverture V1\n\nDate UTC : {report['date_utc']}  \nSource : `{db_path}`  \nSHA-256 SQLite : `{db_hash}`  \nStatut : **AUDIT UNIQUEMENT — aucune validation V4 ni entraînement**.\n\n## Google Trends\n\n- {len(all_topics)} concepts historiques, {len(MARKETS)} marchés : {len(table)} combinaisons possibles.\n- {len(observed_pairs)} séries présentes ; {len(missing_pairs)} absentes (ne jamais interpréter l'absence comme zéro).\n- Période de référence : {start} → {end} ({len(expected_months)} mois).\n- Lignes dupliquées sur la clé concept/pays/mois : {duplicate_months}.\n- Mois manquants dans les séries présentes : {report['google_trends']['missing_months_within_present_series']}.\n\n## Concepts\n\n- Registre : {len(registry)} clés, incluant 31 identifiants historiques dont `oud` (hors périmètre), et 20 identifiants OFF provisoires.\n- Approbations V4 : {approved_v4}.\n- Correspondances candidates OFF : {len(crosswalk)} dont {report['concepts']['suggested_exact_slug_matches']} suggestions exactes, aucune approbation automatique.\n- Le catalogue d'origine des 530 candidats V4 n'a pas été retrouvé.\n\n## Sources descriptives\n\n- OFF : {counts['off_products']} codes-barres distincts et {counts['off_concept_links']} liens candidats, sans les assimiler aux ventes.\n- CAA : {counts['japan_caa']} déclarations réglementaires.\n- MEXT : {counts['japan_mext']} références nutritionnelles.\n- Wikimedia : {counts['wikimedia']} signaux dans des projets linguistiques, non attribués à des marchés consommateurs.\n\n## Fichiers de travail\n\n- `gt_coverage_150_pairs.csv` : couverture globale et lacunes mensuelles.\n- `gt_absent_14_pairs.csv` : séries GT à rechercher, le nombre dans le nom reflète l'état actuel.\n- `gt_coverage_by_market.csv` : synthèse par marché.\n- `off_concept_crosswalk_review_TEMPLATE.csv` : fichier à faire valider ; aucune suggestion n'est approuvée.\n- `coverage_summary.json` : rapport complet et empreintes.\n\nRègle : origine intacte, aucune fusion abusive, aucun Git, aucun entraînement.\n'''
        (out_dir/'README_AUDIT.md').write_text(md,encoding='utf-8')
        print('=== SILLAGE MASTER — COVERAGE AUDIT V1 ===')
        print('SQLite integrity:',integrity,'| SHA256:',db_hash[:16])
        print('GT:',len(all_topics),'concepts ×',len(MARKETS),'marchés =',len(table),'paires possibles')
        print('GT séries présentes:',len(observed_pairs),'| absentes:',len(missing_pairs),'| mois par série:',len(expected_months))
        print('GT série doublons mois:',duplicate_months,'| trous internes:',report['google_trends']['missing_months_within_present_series'])
        for r in by_market:
            print('  ',r['market_iso2'],'présentes:',r['series_present'],'absentes:',r['series_absent'])
        print('Concepts: 31 legacy dont oud (hors périmètre); 20 OFF provisoires; V4 approuvés:',approved_v4)
        print('Correspondances candidates:',len(crosswalk),'| suggestions exactes:',report['concepts']['suggested_exact_slug_matches'])
        print('Sortie:',out_dir)
        print('AUDIT EN LECTURE SEULE — PAS DE GIT — PAS D’ENTRAINEMENT')
        return out_dir, report
    finally:
        con.close()


def main():
    parser = argparse.ArgumentParser(description='Audit de couverture local SILLAGE Data Master, sans mutation de SQLite')
    parser.add_argument('--db', type=Path, help='Chemin vers une base SQLite Master; par défaut, utilise le dernier build local')
    parser.add_argument('--out-base', type=Path, help='Dossier des rapports; par défaut <MASTER>/05_audits')
    args = parser.parse_args()
    master = Path(__file__).resolve().parents[1]
    if args.db:
        db = args.db
    else:
        dbs = sorted((master/'04_master').glob('build_*/sillage_data_master.sqlite'), key=lambda p: p.stat().st_mtime, reverse=True)
        if not dbs:
            raise SystemExit('Aucune base trouvée dans 04_master/build_*/. Utiliser --db <chemin>')
        db = dbs[0]
    out_base = args.out_base if args.out_base else master/'05_audits'
    out_base.mkdir(parents=True, exist_ok=True)
    audit(db, out_base)

if __name__=='__main__':
    main()

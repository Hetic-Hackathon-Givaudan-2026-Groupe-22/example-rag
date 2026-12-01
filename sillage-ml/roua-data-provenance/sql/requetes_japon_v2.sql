-- 1. Produits CAA porteurs du signal MATCHA, y compris « goût matcha ».
SELECT source_record_id, evidence_date, product_name_ja, best_relation_type,
       matched_aliases, source_url
FROM m1_flavor_evidence_v2
WHERE flavor_id='FLV_MATCHA' AND source='CAA'
ORDER BY evidence_date;

-- 2. Saveurs associées dans le MEME dossier CAA ; liens non validés.
SELECT a.source_record_id,a.product_name_ja,
       fa.canonical_name AS concept_a, fb.canonical_name AS concept_b,
       a.evidence_date, a.approval_status
FROM flavor_associations_v2 a
JOIN flavor_concepts_v2 fa ON fa.flavor_id=a.flavor_id_a
JOIN flavor_concepts_v2 fb ON fb.flavor_id=a.flavor_id_b
LIMIT 100;

-- 3. Série temporelle JP de mentions dans les déclarations CAA (et non ventes).
SELECT month_start,notification_mentions,flavor_claim_mentions,
       distinct_companies,point_in_time_validated
FROM m3_flavor_monthly_v2
WHERE flavor_id='FLV_MATCHA'
ORDER BY month_start;

-- 4. Présence documentaire japonaise d'une saveur.
SELECT * FROM m4_flavor_japan_presence_v2
WHERE flavor_id IN ('FLV_MATCHA','FLV_PISTACHIO','FLV_DUBAI_CHOCOLATE');

-- 5. Vérifier la conservation de toutes les sources japonaises V1.
SELECT (SELECT COUNT(*) FROM caa_filings) AS original_caa,
       (SELECT COUNT(*) FROM mext_foods) AS original_mext,
       (SELECT COUNT(*) FROM flavor_product_links_v2 WHERE source='CAA') AS caa_flavor_links,
       (SELECT COUNT(*) FROM flavor_product_links_v2 WHERE source='MEXT') AS mext_food_links;

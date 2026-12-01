-- Exécuter sur sillage_global_evidence_v3.sqlite (nouveau dossier FULL_...).
-- Les étiquettes dans cette base sont des candidats, PAS une vérité terrain.

-- 1. Vérifier que toutes les sources sont présentes.
SELECT 'GOOGLE TRENDS' AS source, COUNT(*) AS n FROM google_trends
UNION ALL SELECT 'CAA JAPAN',COUNT(*) FROM jp_caa_filings
UNION ALL SELECT 'MEXT JAPAN',COUNT(*) FROM jp_mext_foods
UNION ALL SELECT 'OFF COMPLETE',COUNT(*) FROM g_off_products;

-- 2. Cas Givaudan : produit « chocolat Dubaï » avec piste « pistache ».
SELECT p.product_name, p.ingredients_text, a.concept_id_a, a.concept_id_b,
       a.relationship, p.source_url
FROM g_off_flavor_pairs a
JOIN g_off_products p ON p.row_id=a.row_id
WHERE a.concept_id_a='FLV_DUBAI_CHOCOLATE'
  AND a.concept_id_b='FLV_PISTACHIO'
LIMIT 30;

-- 3. Traces de pistache dans le NOM ou les INGREDIENTS.
SELECT p.product_name,m.source_field,m.relation_type,m.matched_alias,
       m.evidence_excerpt,p.source_url
FROM g_off_flavor_mentions m JOIN g_off_products p ON p.row_id=m.row_id
WHERE m.concept_id='FLV_PISTACHIO' LIMIT 40;

-- 4. NOUVEAUX tags ingrédients, sans limite artificielle de 200 concepts.
SELECT tag,product_count,example_barcode,discovery_status
FROM g_off_tag_discovery ORDER BY product_count DESC LIMIT 100;

-- 5. Un tag précis est relié à tous les produits qui le mentionnent.
SELECT p.product_name,p.barcode,p.created_off_record,p.source_url
FROM g_off_tag_links l JOIN g_off_products p ON p.row_id=l.row_id
WHERE l.tag='en:pistachio' LIMIT 50;

-- 6. DONNEES JP : enregistrements réels, datés et qualifiés par juridiction.
SELECT concept_id,country_iso2,geo_basis,source_family,record_date,
       evidence_relation,source_record_id
FROM v_g_country_presence
WHERE concept_id='FLV_MATCHA' AND country_iso2='JP' LIMIT 40;

-- 7. Series M3 sans confondre les types d'événements.
SELECT * FROM v_g_m3_source_signals
WHERE concept_id='FLV_MATCHA' AND country_iso2='JP'
ORDER BY period_start DESC LIMIT 30;

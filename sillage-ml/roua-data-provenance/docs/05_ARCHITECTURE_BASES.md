# Architecture réelle des données et schémas

## Deux familles de bases conservées

### A. Séries temporelles Google Trends

- **V1 master** : `google_trends` dans la base maître historique, 30 concepts, 12 784 lignes, 136 séries.
- **V3 assemblage 150** : 66 889 observations de 150 concepts, 724 séries représentées, chacune associée à une source et à un périmètre de normalisation. QA `CANDIDATE_NOT_RELEASE_READY` avant finalisation.
- **Finalisation technique SQLite** : `sillage_gt150_tech_curated.sqlite` avec `observations_all`, `series_qa` et vue `observations_model_technical_pass`. Production réelle locale `GT150_TECH_20261201T115640Z` ; 59 784 lignes admissibles / 7 105 en revue, 636 séries admissibles / 88 en revue. Les données restent aussi présentes dans `observations_all` pour assurer la traçabilité.
- **Exports M1** : CSV long `ingredient,country,date,source,metric,value,normalization_scope,is_synthetic,source_url`.
- **Exports M3/M4** : CSV séries de 94 mois avec clés `topic_id,country_iso2,period_start,value,normalization_scope_id`, flags QA. Le filtre porte sur la qualité technique et la complétude, **pas** sur la vérité commerciale.

### B. Preuves documentaires OFF/Japon/Wikimedia

- Master V1 initial : `google_trends`, `wikimedia`, sous-ensemble `off_products`/`off_concept_links` et références CAA/MEXT.
- `sillage_global_evidence_v3.sqlite` : scan global OFF, lexique candidats, relations de mentions et cooccurrences, inventaire des tags ingrédients, lignes Japon V2 sous `jp_`, copies des tables historiques. Tables principales `g_off_products`, `g_off_flavor_mentions`, `g_off_product_flavors`, `g_off_flavor_pairs`, `g_off_tag_discovery`, `g_off_tag_links`, `g_off_market_claims` ; vues `v_g_m5_off_documents` et autres vues métier documentées dans le code source.
- La description **exacte des tables et colonnes constatées** dans la V3 locale est conservée dans `schemas/SCHEMA_V3_REEL.json` (export d'audit en lecture seule). Les exemples SQL sont sous `sql/`.
- Pas de mélange naïf des périodes temporelles Google, des dates de création OFF et des dates de déclaration CAA dans une « courbe de ventes » fictive.

## Entités métier minimales

- `concept_id` / `topic_id` : identifiant canonique du concept alimentaire ; certains liens GT→FLV restent proposés mais **non validés**.
- `country_iso2` : territoire de requête GT ; pays **déclaré** dans OFF ; juridiction CAA pour JP. Même format ISO2 mais **sémantique de pays différente**.
- `period_start` : mois Google Trends ; date de **fiche** OFF et date **réglementaire** CAA étiquetées explicitement sans assimilation.
- `normalization_scope_id` : identifiant d'export Google Trends, conservé pour empêcher comparaisons de niveaux non cohérentes.
- `source_record_id` : code-barres OFF / identifiant CAA / référence MEXT / identifiant de série GT.
- `evidence_type`, `quality_status`, `source_url`/fichier, `sha256` : trace d'une affirmation et de son statut.

## Modèle de requête documentaire M5

`concept métier` → rechercher documents exacts OFF/CAA/MEXT → filtrer les preuves non ambiguës et garder provenance/horodatage → fournir un petit nombre de fiches pertinentes à M5 → générer explication sourcée + recommandations **exploratoires**. Les 4,94 M produits OFF n'ont **pas** été tous indexés dans un vecteur RAG ici ; un accès SQL filtré est plus réaliste pour la démo.

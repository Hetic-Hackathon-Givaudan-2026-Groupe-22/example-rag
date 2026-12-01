# Sources, portée, provenance et droits

| Source | Collecte / fichiers | Indicateur réellement documenté | Ce que l'on **ne peut pas** déduire |
|---|---|---|---|
| Google Trends | Historique V1 30 concepts, exports manuels en comparaison cinq termes + quelques `pytrends` | Indice relatif d'intérêt de recherche (0–100) par terme, pays et export | Ventes, volume absolu, taux de pénétration, comparabilité entre lots non alignés |
| Wikimedia | Export de pages par projet de langue ; 11 776 observations 2019–2026 | Consultation d'articles dans une édition linguistique | Audience localisée dans un pays ; adoption commerciale |
| Open Food Facts | Dump TSV/CSV gzip OFF original (SHA-256 dans QA V3), 4 940 837 fiches parcourues | Présence documentaire d'un produit, nom, ingrédients, tags, pays déclarés, timestamp de fiche | Vente, popularité, lancement produit, pays d'origine culinaire |
| Japon CAA | Dix fichiers CSV officiels distincts ; 11 680 déclarations | Déclaration réglementaire et ses dates (notification, retrait ou date prévue) | Vente effective ni historique de lancement réel |
| Japon MEXT | Référentiel composition des aliments ; 2 538 codes | Référence nationale des familles et composants alimentaires | Série mensuelle de popularité ni preuve de nouveau produit |
| YouTube / TikTok | Investigations antérieures documentées, **hors collecte de cette release** | Potentiel documentaire exploratoire | Pas de dataset temporel M1–M3 substituable à Google Trends |

## Provenance / règles

- Chaque valeur temporelle doit conserver `topic_id`, `country_iso2`, `period_start`, `metric`, `value`, `source`, `normalization_scope_id`, `source_url`/fichier d'export et les indicateurs de qualité.
- En comparaison cinq termes, les **cinq séries partagent un périmètre d'export**, pas une échelle universelle comparable à un autre lot, ni à un autre pays.
- `is_synthetic=false` pour les collectes réelles ; les fixtures de tests ne doivent jamais entrer dans les jeux d'entraînement de production.
- `<1` est une valeur censurée/non exacte ; ne pas la convertir automatiquement en 0 ou 0.5 mesuré.
- OFF code-barres conservé comme **chaîne**, notamment pour préserver les zéros initiaux. Une fiche et une relation produit–concept ne sont pas le même enregistrement.
- `created_datetime` d'OFF = date de création de la **fiche**. `notification_date` CAA = date **réglementaire**. Aucune des deux ne mesure des ventes historiques.
- Les relations `PRODUCT_NAME_MENTION`, `INGREDIENT_TEXT_MENTION`, `INGREDIENT_TAXONOMY_TAG`, `FLAVOR_CLAIM_TEXT` ne sont pas interchangeables. `chocolat + pistache` relève d'une coprésence documentée, pas d'une attribution certaine de saveur.

## Droit de redistribution

- **OFF : licence ODbL (avec obligations de partage/attribution selon usages)** : vérifier les conditions avant tout mélange ou redistribution d'une base dérivée avec des données propriétaires.
- **Google Trends** : vérifier les conditions en vigueur d'export et de republication ; une collecte via interface web ne vaut pas autorisation de publier des historiques bruts sur GitHub public.
- **CAA et MEXT** : respecter leurs mentions de réutilisation et conditions applicables aux jeux concernés ; ne pas présumer que toute donnée publique peut être redistribuée sans attribution ou contraintes.
- **Ce commit publie code, catalogues de recherche, contrôles agrégés, schéma et méthodologie** : pas le dump OFF, les CSV historiques complets Google, ni les fichiers de déclarations tiers. Des scripts et catalogues ne constituent pas une licence pour les données.
- Ne pas publier de clés API, de comptes/cookies, de données personnelles supplémentaires ni les chemins Windows absolus des manifestes originaux.

## Sources officielles (liens de consultation, pas preuve de droits illimités)

- https://world.openfoodfacts.org/data
- https://opendatacommons.org/licenses/odbl/1-0/
- https://trends.google.com/trends/explore
- https://support.google.com/trends/answer/4365538?hl=fr
- https://support.google.com/trends/answer/4359550?hl=fr
- https://developers.google.com/search/apis/trends
- https://www.caa.go.jp/policies/policy/food_labeling/foods_with_function_claims/
- https://www.mext.go.jp/a_menu/syokuhinseibun/

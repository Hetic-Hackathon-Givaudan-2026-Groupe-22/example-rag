# Open Food Facts — du pilote au scan global de 4,94 M de fiches

## 1. But et périmètre

OFF apporte des **preuves produits et compositions documentées** pour contextualiser les tendances : fiches, noms de produits, ingrédients déclarés, catégories, pays indiqués, date de création de fiche. Ce n'est ni un historique de ventes ni une série d'intérêt de recherche.

## 2. Acquisition initiale et pilote

- Dump `en.openfoodfacts.org.products.csv.gz` conservé sur le PC, SHA-256 `22d3bf9aedc7d1a350d22c4cdea355f465f5eefbf592f4136028465e042c5575` selon `BILAN_QA_GLOBAL_V3.json`.
- Pipeline OFF bulk V2, puis correctif V2.1 SQLite : code disponible dans `scripts/off/off_bulk/`. Premier scan du dump : environ 4,94 M fiches parcourues ; filtrage sur 20 concepts pilotes.
- Après nettoyage : 63 374 produits uniques avec codes-barres en texte, 65 150 liens produit–concept ; 1 676 codes-barres reliés à plusieurs concepts, **à conserver**, pas supprimer comme doublons ; 29 257 correspondances du pilote seulement nom/catégorie, à revoir.

## 3. Enrichissement OFF Flavors V2 (sur le sous-ensemble pilote uniquement)

- Dictionnaire de 207 concepts, 200 concepts avec une preuve candidate.
- 276 058 liens produit–concept ; 482 789 mentions avec champ d'origine ; 22 576 co-mentions dans les noms ; 6 121 tags découverte ; 33 397 couples produit–marché déclaré.
- Relations distinctes : nom (`PRODUCT_NAME_MENTION`), texte ingrédient (`INGREDIENT_TEXT_MENTION`), taxonomie (`INGREDIENT_TAXONOMY_TAG`), revendication d'arôme (`FLAVOR_CLAIM_TEXT`), catégorie et ancien lien pilote.
- Exemples : chocolat Dubaï + pistache lorsque **les deux mentions existent réellement**. Une mention « goût pistache » n'implique pas de pistache comme ingrédient physique. Une co-mention ne prouve pas une recette ou un accord aromatique intentionnel.
- Production de sorties M1–M5 à titre documentaire (dont un JSONL candidat pour M5), **pas** de labels M2 ni d'historique des ventes.

## 4. Pourquoi le scan global V3

Le pilote de 63 374 fiches était **préfiltré** sur 20 concepts, donc ne permettait pas une découverte non biaisée de saveurs dans les 4,94 M fiches. Le script `scripts/off/sillage_global_full_off_v3.py` est passé sur l'ensemble de l'archive OFF locale. Test préalable sur 3 000 fiches du pilote avec bases Google/Japon : 35 paires de preuves chocolat Dubaï–pistache, résultat de test seulement.

**Bilan local FULL V3**, confirmé dans `BILAN_QA_GLOBAL_V3.json` :

| Indicateur | Volume |
|---|---:|
| Lignes parcourues | **4 940 837** |
| Fiches avec hit lexique connu | **2 305 605** |
| Tentatives d'insertion de mentions saveurs | 10 406 424 |
| Tentatives d'insertion de paires candidates | 12 482 794 |
| Tags ingrédients distincts | **2 035 190** |
| Liens produit–tag ingrédients | **32 528 862** |
| Expressions découvertes dans noms | 19 509 |
| Concepts saveurs globaux **candidats** | **1 096** |
| Agrégats mensuels de dates de création fiche | 63 900 |
| Intégrité SQLite | `ok` |

Les millions de liens et les « tentatives d'insertion » ne correspondent pas au nombre de concepts **uniques**, ni à des ventes. L'exécution conserve les sources originales ; les tables `g_off_*` comprennent l'index des produits, les mentions, tags, paires, pays déclarés et dates des fiches.

## 5. Audit et arbitrage du 1er décembre

Le rapport réel `SILLAGE_AUDIT_V3_20261201T080727Z.zip` a exposé des noms génériques, collisions d'alias, mappings Google non approuvés, ingrédients techniques (`sugar`, `salt`, `flavouring`, etc.) et associations non significatives. Tous les `FLV_*` sont des **candidats non validés**. Le choix pour la deadline : **arrêter le développement d'un classifieur d'arômes signature**, conserver les données et les exploiter en **bibliothèque documentaire M5 RAG/LLM**, via retrieval ciblé en SQLite, références, types de preuves et recommandations exploratoires distinctes des faits.

## 6. Contraintes et diffusion

- `created_datetime` OFF = date de **création du record**. Aucune inférence de date de lancement ou de ventes.
- `countries_tags` OFF = pays **déclarés**, pas marché de consommation effectivement mesuré et encore moins origine culturelle de l'aliment.
- Ne pas injecter tous les tags ingrédients dans le classifieur M2 comme des labels. `sugar/salt/water` ne sont pas automatiquement des saveurs émergentes.
- Éviter d'indexer les 4,94 M documents de façon indiscriminée pour la démo ; `SQLite filtre concept → top preuves → RAG`.
- **ODbL** : pas de republication de la base complète ici ; attribution, partage et éventuel mélange propriétaire à valider.

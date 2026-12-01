# Japon — déclaration CAA, référence MEXT et enrichissement lexical

## Source CAA

- Dix parties CSV **officielles distinctes** à date de collecte 30 novembre 2026, et un téléchargement supplémentaire redondant. Dédoublonnage par identifiant de déclaration après examen des contenus.
- **11 680 déclarations uniques** retenues, avec métadonnées réglementaires disponibles. Indicateurs de retrait et dates prévues conservés quand présents.
- `notification_date` = déclaration au régulateur, **pas** vente ou lancement du produit. `planned_sale_start_date` = date prévue, **pas** date observée. `country_iso2=JP` = pays du référentiel réglementaire, **pas pays d'origine de la saveur**.
- Script d'import original : `scripts/japan/import_jp_caa_v1.py` ; normalisation/jointure `scripts/japan/sillage_japan_clean_v1.py`.

## Source MEXT

- Tableau national de composition alimentaire japonais : **2 538 références de produits alimentaires** par code, 58 colonnes/attributs de composition identifiés dans les travaux. Ce sont des **références génériques**, pas 2 538 sorties de nouveaux produits, et aucune série de ventes mensuelles.
- Les colonnes, codes, formats JP et conversions sont documentés dans les kits locaux MEXT ; le présent commit n'inclut pas les données source brutes sans révision des droits.

## Base Japon / evidence V1 puis Flavors V2

| Mesure | Résultat |
|---|---:|
| Déclarations CAA | 11 680 |
| Références MEXT | 2 538 |
| Concepts alimentaires/saveurs candidats dans Flavors V2 | **982** |
| Déclarations CAA où au moins un concept détecté | 4 603 |
| Liens distincts déclaration→concept CAA | 6 096 |
| Co-mentions candidates | 2 759 |
| Expressions candidates à revoir | 739 |
| Tables V2 copiées avec préfixe `jp_` dans Global V3 | **29** |

Une déclaration peut contenir plusieurs concepts ; une mention peut relever du **nom**, d'un **texte réglementaire** ou d'un **ingrédient apparent**. Les rapprochements japonais peuvent être lexicalement ambigus : `flavor_global_crosswalk_review_v2` et les lexiques ne sont pas des validations métier.

## QA et usage final

La base Japon Flavors V2 s'appuie sur les vraies déclarations et références fournies. Le QA du kit signale `sqlite_integrity=ok`, mais **pas de revue indépendante des sens japonais**, ni de validité point-in-time des archives CAA. Ne jamais réécrire les notifications historiques comme si l'ensemble des informations était connu à leur date : risque de fuite temporelle.

**Place décidée dans la démo :** preuves documentaires M5 RAG et contexte Japon M4, **sans remplacer Google Trends** comme historique principal de M1/M3/M4 et **sans inventer les labels M2**.

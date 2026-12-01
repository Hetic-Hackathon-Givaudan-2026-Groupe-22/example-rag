# SILLAGE × Givaudan — Journal technique Data & provenance

**Réalisation, exécution locale et documentation : Roua Cherni — [@ROUA27](https://github.com/ROUA27)**  
**Période couverte : 30 novembre – 1er décembre 2026**  
**Projet : HETIC Hackathon Givaudan / Groupe 22**  
**Nature : archive méthodologique personnelle et reproductible, distincte du compte rendu collectif.**

> **Point d'arrêt au 01/12/2026 :** 150 concepts Google Trends représentés, 66 889 observations assemblées ; 147 concepts et 636 séries *techniquement admissibles* à l'expérimentation, 88 séries en revue. Source OFF globale : 4 940 837 fiches parcourues, base SQLite intègre. Le statut **TECHNICAL_PASS n'est pas une validation scientifique** ; les modèles M1–M4 n'ont pas été réentraînés ici, M2 ne dispose pas de 120 nouveaux labels vérifiés, et aucun CNN n'a été entraîné par cette livraison.

## Périmètre de ce dépôt

Ce dossier met en archive **le code, la méthode, les catalogues de recherche, les preuves de QA et les schémas**, pas un export public automatique de données tierces. Les fichiers volumineux et les données Google Trends, OFF et CAA/MEXT restent sur le PC de l'autrice, référencés dans `docs/09_BASES_LOCALES_ET_MANIFESTES.md`.

- **Historique des opérations** : [00 — Chronologie détaillée](docs/00_CHRONOLOGIE_30NOV_01DEC.md)
- **Sources et droits** : [01 — Sources / provenance](docs/01_SOURCES_DROITS.md)
- **Google Trends (30 → 150)** : [02 — Procédure complète, exports manuels et automatisation](docs/02_GOOGLE_TRENDS_30_150.md)
- **Open Food Facts** : [03 — Scan global, sélection, enrichissement, limites](docs/03_OPEN_FOOD_FACTS.md)
- **Japon CAA / MEXT** : [04 — Import, contrôles et enrichissement](docs/04_JAPON_CAA_MEXT.md)
- **Architecture & bases SQLite** : [05 — Modèle de données / vues](docs/05_ARCHITECTURE_BASES.md)
- **Contrôles et critères de livraison** : [06 — QA et limitations](docs/06_QUALITE_ET_VALIDATION.md)
- **Interfaces M1–M5 et décision produit** : [07 — Contrats des modules](docs/07_CONTRATS_M1_M5.md)
- **Commandes reproductibles** : [08 — Guide de reproduction](docs/08_REPRODUCTION_COMMANDES.md)
- **Bases locales exactes** : [09 — Référentiel d'emplacements](docs/09_BASES_LOCALES_ET_MANIFESTES.md)
- **Limites et décisions de périmètre** : [10 — Arbitrages](docs/10_DECISIONS_LIMITES.md)
- **Inventaire des scripts source** : [11 — Historique du code](docs/11_INVENTAIRE_SCRIPTS.md)

## Inventaire publié

| Type | Sous-dossier | Contenu |
|---|---|---|
| Guides | `docs/` | Compte rendu détaillé, étapes, décisions, restrictions |
| Scripts exacts | `scripts/master/`, `scripts/off/`, `scripts/japan/`, `scripts/google_trends/` | Copie des scripts livrés/testés durant les travaux, sans données RAW |
| Catalogues de collecte | `catalogues/` | Identifiants de 150 concepts, 115 candidats, 23 groupes de 5 par marché, correspondances d'export, HTML d'accès |
| Résultats QA | `qa/` | Bilan OFF V3, QA Japon/OFF V2, couverture GT, résumé de la finalisation technique |
| Schémas et requêtes | `schemas/`, `sql/` | Définition des tables/colonnes et exemples SQL |
| Manifestes | `MANIFEST_SCRIPTS_SHA256.json` | Empreintes des scripts enregistrés ici |

Les tableaux et rapports publiés documentent **les traitements réels exécutés** ; ils n'impliquent pas que des résultats d'entraînement CNN, ni qu'un classement définitif buzz/durable sur 150 concepts existe.

### Formule métier figée pour la démonstration

**M1/M2/M3/M4 : signaux de recherche et trajectoires temporelles Google Trends** (M2 expérimental, labels incomplets) ; **M5 : RAG documentaire**, récupérant fiches OFF, ingrédients, références japonaises, sorties réelles M1–M4, puis proposant des **pistes exploratoires sourcées**. Le projet ne prétend **pas mesurer une augmentation de ventes** avec Google Trends.

### Reproduction

Les scripts ont été conçus pour le répertoire Windows `C:\Users\chadh\Projects\Givaudan` ; voir `docs/08_REPRODUCTION_COMMANDES.md` pour les dépendances et dossiers d'entrée. Certains scripts requièrent des fichiers non redistribués et ne s'exécutent donc pas sur un clone Git vierge : c'est intentionnel.

### Publication des données

Ne pas pousser le dump OFF, les bases SQLite de grande taille, les exports Google Trends ni les exports CAA/MEXT sans vérifier leurs licences et conditions de réutilisation. OFF applique l'ODbL ; les règles Google Trends et des sources japonaises peuvent différer. Les manifestes QA et scripts ne sont pas une autorisation de republication des données.

# SILLAGE × Givaudan — Compte rendu journalier du groupe Data (Groupe 22)

**Date :** lundi 30 novembre 2026  
**Projet :** SILLAGE — détection, caractérisation et anticipation des tendances alimentaires et aromatiques  
**Équipe rédactrice :** **Groupe Data — Groupe 22 (HETIC × Givaudan)**  
**Nature du document :** compte rendu du **groupe Data** : collecte, ingénierie des données, détection aromatique et point de suivi des travaux M3/M5  
**Périmètre :** travaux Data réalisés ou vérifiés au cours de la journée et suivi technique M3/M5 à partir des livrables disponibles ; antériorité des jeux Google Trends et des livrables M3 historiques explicitement signalée.

> **Principe métier confirmé.** SILLAGE étudie la **présence observée d'un ingrédient, d'une saveur, d'un arôme ou d'une association dans les produits et les sources d'un marché**, et non la « nationalité » d'un aliment. Une mention « goût pistache », « arôme pistache » ou un ingrédient pistache est un **signal candidat PISTACHE**, avec un type de preuve distinct. Un même produit peut contribuer à plusieurs concepts : par exemple **chocolat Dubaï + pistache** lorsque ces éléments sont documentés dans le nom ou la composition. SILLAGE exploite ces signaux pour ses modèles ; aucune source descriptive n'est tenue de fournir, à elle seule, une mesure directe de popularité.

## 1. Synthèse opérationnelle

La journée a permis de **sécuriser, normaliser, auditer et assembler les sources disponibles** dans une base relationnelle SQLite, puis de construire deux **enrichissements métier orientés saveurs** (Japon, Open Food Facts) et de préparer un traitement **global V3** intégrant Google Trends, Wikimedia, Japon et l'export OFF entier. Les données brutes, les anciens livrables et les résultats de tests ont été conservés ; le travail a été conçu de façon additive, sans écrasement.

| Chantier | État au 30/11/2026 | Résultat vérifié |
|---|---|---|
| Archivage et contrôle des sources | **FAIT** | 36 fichiers initialement copiés/vérifiés, deux historiques Wikimedia et six versions d'entrées/sorties Google Trends ajoutés et tracés par empreintes SHA-256 |
| Historique Google Trends et Wikimedia | **FAIT — normalisation structurelle** | 12 784 observations Google Trends et 11 776 observations Wikimedia 2019–2026 conservées ; version Wikimedia 2015–2026 (15 212) archivée séparément |
| Open Food Facts — traitement pilote et extraction d'informations de saveurs | **FAIT sur le corpus pilote** | 63 374 produits, 65 150 liens initiaux ; V2 : 276 058 liens produit–concept et 22 576 associations candidates |
| Japon — collecte CAA + MEXT, contrôles et base métier | **FAIT** | 11 680 déclarations CAA, 2 538 références MEXT ; V2 aromatique : 982 concepts candidats, liens et associations datées |
| Première base maître relationnelle | **FAIT** | SQLite V1 : sept tables de données, intégrité `OK`, zéro lien OFF orphelin |
| Intégration et programme global Google + Japon + OFF | **CODE PRÉPARÉ ET TESTÉ** | Test V3 sur 3 000 produits OFF déjà collectés + vraies bases Japon/Google : intégrité OK, 35 co-preuves chocolat Dubaï–pistache |
| **Exécution V3 sur tout l'export OFF** | **À CONFIRMER PAR EXÉCUTION LOCALE** | Le dump d'environ 1,55 Go compressé reste sur le PC ; aucun résultat `FULL` ne doit être annoncé avant le rapport réel et le marqueur `.COMPLETED_FULL` |
| M3 — prototype d'amélioration | **PROTOTYPE LOCAL ÉVALUÉ** | Hybride Last Value / ML trois blocs : MAE 9,1779 sur un test temporel à horizon 1 mois ; contrôles QA supplémentaires préparés |
| M5 — comparaison LLM/RAG | **CODE ET PROTOCOLE SUR GIT ; SYNTHÈSE COMPARATIVE PRUDENTE** | Benchmark à 15 questions disponible, branches de travail Qwen/Ministral consultées ; aucun tableau chiffré complet et vérifiable entre les deux modèles n'a été retrouvé dans les sources accessibles lors de la rédaction |

**Important :** « FAIT » signifie que le livrable ou le contrôle correspondant a été créé et exécuté, **pas** que tous les concepts sont validés sémantiquement, que les droits d'entraînement sont accordés ou que les cinq modèles sont entraînés. La base constitue le socle commun de données et de preuves pour M1 à M5.

## 2. Data engineering — collecte, extraction et provenance

### 2.1. Recensement et sécurisation des données — FAIT

- Création du répertoire de travail `SILLAGE_DATA_MASTER_V1`, avec séparation des sources originales, copies, staging, données nettoyées, bases maîtres, audits et manifestes.
- Inventaire puis copie **non destructive** de **36 fichiers** planifiés dans la base maître ; contrôle SHA-256 des copies. L'export OFF massif, initialement différé en raison de sa taille, a ensuite été inclus et vérifié.
- Conservation des originaux et sorties avec les scripts `sillage_master_setup_v1.py` (`audit`, `copy`) puis `sillage_master_preclean_audit_v1.py`.
- Archivage des deux historiques Wikimedia : **11 776** observations 2019–2026 et **15 212** observations 2015–2026. Les **11 776 identifiants** du premier fichier existent dans le second, et les **3 436 identifiants supplémentaires** concernent exclusivement 2015–2018 ; aucune différence sur les quatre champs contrôlés (`topic_id`, `period_start`, `wiki_project`, `value`) pour les identifiants communs.
- Archivage de **six fichiers Google Trends** d'entrée et de sortie hérités, représentant **quatre contenus SHA-256 distincts**. Ces copies de pipeline ne sont pas automatiquement qualifiées d'exports HTTP RAW originaux de Google Trends.
- Les rapports d'audit et manifestes de provenance sont conservés à chaque étape.

### 2.2. Historique Google Trends et Wikimedia — FAIT pour le nettoyage structurel

**Google Trends :** 12 784 lignes, 30 concepts historiques, 136 séries `concept × marché` sur FR, US, JP, KR et AE, de janvier 2019 à octobre 2026. Les séries existantes ont chacune 94 points mensuels ; **14 combinaisons** sur 150 possibles manquent. Le nettoyage V1 a classé **12 628 observations candidates** et **156 observations `inferieur_a_1`**. La revue V2 conserve ces 156 valeurs comme **censurées (< 1)** : le proxy `0.5` ne doit pas être interprété comme une mesure exacte. Les indices Google Trends 0–100 sont relatifs à leurs fenêtres de normalisation et ne doivent pas être comparés directement entre périmètres incompatibles.

**Wikimedia :** sur le lot 2019–2026 (11 776 observations ; 21 identifiants, dont un hors périmètre alimentaire), la revue V2 a produit :

- **10 025** signaux linguistiques candidats exploitables avec leur projet Wikipédia ;
- **997** associations concept/page à contrôler ;
- **754** observations du concept `oud` conservées hors périmètre alimentaire.

Les projets linguistiques Wikipédia ne sont **pas** automatiquement assimilés à des pays de consommation. La différence avec l'ancien chiffre documentaire de 12 690 observations Wikimedia reste à rapprocher.

**Scripts livrés et exécutés :** `sillage_historical_clean_v1.py`, `sillage_historical_review_v2.py`. **Conservation totale vérifiée :** 12 784/12 784 Google Trends et 11 776/11 776 Wikimedia.

### 2.3. Open Food Facts — extraction, nettoyage et découverte de saveurs — FAIT sur le pilote

- Exploitation de l'export officiel OFF compressé (`en.openfoodfacts.org.products.csv.gz`, environ **1 546 786 108 octets**) ; le premier traitement a parcouru **4 940 837 fiches** et retenu les correspondances avec **20 concepts pilotes**. Ce filtrage initial **ne représente pas l'intégralité des produits OFF**.
- Constitution de **65 150 liens candidat produit–concept**, correspondant à **63 374 codes-barres distincts**. Les identifiants sont conservés comme texte afin de préserver les zéros initiaux.
- Nettoyage `sillage_off_clean_v1.py` : table des produits uniques, table séparée des liens avec les concepts, statut de correspondance, attributs descriptifs et alertes qualité. **1 676 codes-barres** sont associés à plusieurs concepts : ces liens ne sont pas des doublons à supprimer. **360** indicateurs de complétude antérieurs étaient surévalués. **29 257** liens de l'ancien lot reposent uniquement sur nom ou catégorie et restent candidats à examen.
- Extension **Open Food Facts Flavors V2** : analyse des **noms de produits, listes et tags d'ingrédients, catégories et mentions de saveurs/arômes**. Une fiche peut porter plusieurs concepts et plusieurs types de preuve (`PRODUCT_NAME_MENTION`, `INGREDIENT_TEXT_MENTION`, `INGREDIENT_TAXONOMY_TAG`, `FLAVOR_CLAIM_TEXT`, etc.).
- **Résultats V2 sur 63 374 produits préfiltrés :** **207 concepts recherchés**, **200 retrouvés**, **276 058 liens produit–concept**, **22 576 co-mentions candidates dans les noms**, **6 121 tags d'ingrédients supplémentaires en file de découverte**, **23 684 observations mensuelles** issues des dates de **création de fiches OFF** (et non de lancement commercial), **622 agrégats concept–marché**. Les **65 150 liens initiaux** sont conservés dans une table d'historique.
- Les **pays déclarés dans les fiches OFF** sont des éléments de preuve documentaire, sans attribution d'origine gastronomique à un concept ni preuve automatique de vente effective.

**Scripts et données :** `sillage_off_clean_v1.py`, `sillage_build_off_flavors_v2.py`, `off_flavor_lexicon_v2.json`, bases SQLite, sorties M1–M5, contrôles d'intégrité et SHA-256.

### 2.4. Japon — CAA et MEXT — FAIT

**CAA (Consumer Affairs Agency)**

- Téléchargement, conservation et contrôle des **10 parties CSV officielles distinctes** ; un téléchargement supplémentaire `_1(1).csv` était un doublon et n'a pas été compté comme onzième source.
- Import de **11 680 déclarations réglementaires**, **11 680 identifiants uniques**, **0 doublon**. **5 160** déclarations portent une date de retrait administratif ; **6 407** portent sur des comprimés/capsules, **4 992** sur d'autres aliments transformés et **281** sur des produits frais. Les lignes comprimés/capsules restent présentes mais distinguées.
- Conservation des informations de produit, entreprise, catégorie, composants fonctionnels, **date de déclaration**, date de révision, **date prévue de commercialisation**, date de retrait et date de l'export. Une date prévue de vente n'est pas une date de vente réelle.

**MEXT (référentiel de composition des aliments)**

- Import des **2 538 références alimentaires** avec leurs codes, noms, groupes et **58 colonnes nutritionnelles**, sans forcer les mentions telles que `Tr`, `-` ou les valeurs annotées en nombres arbitraires.
- Conservation du fichier XLSX officiel original et de son empreinte ; pas de faux événement de lancement ou de vente attribué à MEXT.

**Relation au Japon et règle SILLAGE :** toutes les déclarations CAA sont rattachées à `JP` au titre de **juridiction réglementaire** ; les références MEXT sont rattachées à `JP` en tant que **référentiel nutritionnel national**. Nous observons ainsi une **preuve de présence documentaire ou réglementaire au Japon** ; aucun aliment n'est déclaré intrinsèquement « japonais » et aucune vente n'est inférée.

**V2 Japon orientée Givaudan — saveurs, ingrédients et associations :**

- **982 concepts aromatiques/alimentaires candidats**, avec **1 162 alias** ; ne pas les confondre avec 982 aliments uniques définitivement validés.
- **4 603 déclarations CAA** possédant au moins un signal textuel identifié ; **7 077** sans rapprochement automatique restent intégralement conservées.
- **6 096 liens** `concept × déclaration CAA`, **3 415 liens** `concept × référence MEXT` et **2 759 associations candidates**.
- **739 expressions** placées dans la file de découverte/révision ; **32 760 lignes mensuelles** et **87 840 lignes hebdomadaires** de représentation des signaux datés selon les règles du pipeline. Il s'agit de lignes de série construites, **pas** d'autant de déclarations distinctes.
- Prise en compte explicite des mentions comme « goût matcha » et de plusieurs concepts par produit, même sans preuve physique d'une substance dans la formulation ; le type de preuve reste enregistré. Les co-mentions ne prouvent pas une recette ou une association sensorielle réelle.

**Scripts livrés et exécutés :** import CAA/MEXT, `sillage_japan_clean_v1.py`, `sillage_build_japan_flavor_v2.py`. **Contrôles :** intégrité SQLite `OK`, zéro doublon des identifiants sources, conservation intégrale 11 680 + 2 538.

### 2.5. Sources complémentaires — état documentaire

- **Food Safety Korea / C002 :** un échantillon d'API de **5 produits** avait été récupéré ; accès élargi bloqué par les conditions d'authentification. **Non intégré** comme corpus coréen complet.
- **Émirats (Dubai Pulse / données publiques) :** essais de récupération non concluants (timeouts/accès). **Aucune base nationale complète revendiquée**.
- **GDELT :** limitation HTTP 429 lors des essais, sans nouveau lot exploitable confirmé.
- **TikTok / Creative Center :** piste officielle examinée pour des signaux agrégés, mais droits et export complet réutilisable non établis ; **aucune vidéo collectée par contournement** et aucun volume inventé.

Ces limites sont documentées ; elles ne remettent pas en cause les données déjà intégrées.

## 3. Nettoyage, modèle de données et intégration — FAIT pour V1/V2 ; V3 en préparation de production

### 3.1. Assemblage SQLite initial — FAIT

Le script `sillage_master_build_v1.py` a créé une base relationnelle avec **sept tables de données** et registres de provenance :

| Table | Lignes importées |
|---|---:|
| `google_trends` | 12 784 |
| `wikimedia` | 11 776 |
| `off_products` | 63 374 |
| `off_concept_links` | 65 150 |
| `off_concepts` | 20 |
| `japan_caa` | 11 680 |
| `japan_mext` | 2 538 |

**Contrôles réussis :** SQLite `integrity_check=OK`, **0 lien OFF orphelin** ; aucune table source remplacée. Le registre comporte 31 identifiants historiques (dont `oud`, hors périmètre), 20 identifiants pilotes OFF et **0 identifiant V4 approuvé** ; ne pas interpréter leur somme comme un décompte d'aliments uniques.

Une intégration V2 distincte ajoute des index/vue de consultation transversale pour les **167 322 enregistrements** structurés, sans transformer artificiellement l'ensemble en une seule série de popularité. Les bases thématiques Japon Flavors V2 et OFF Flavors V2 sont prêtes à être raccordées par les concepts candidats et les tables de correspondance.

### 3.2. Traitement global V3 — CODE LIVRÉ, TEST D'INTÉGRATION FAIT, BALAYAGE COMPLET EN ATTENTE

**Livrable :** `SILLAGE_GLOBAL_OFF_JAPON_GOOGLE_V3_KIT_2026-11-30.zip` et script `sillage_global_full_off_v3.py`.

Le programme a été conçu pour parcourir **tout le fichier compressé OFF local**, sans la restriction initiale des 20 concepts, et produire une **base SQLite additive unique** contenant les tables historiques Google Trends/Wikimedia, les tables japonaises V2 et les produits OFF complets. Il indexe :

1. tous les produits OFF (y compris sans saveur reconnue), codes-barres, noms, catégories, marques, dates de fiche et pays déclarés ;
2. les mentions de saveurs, ingrédients et arômes avec **champ de preuve exact**, type de mention et liaison plusieurs-à-plusieurs ;
3. les **co-mentions entre nom de produit et liste d'ingrédients**, pour retrouver notamment **chocolat Dubaï + pistache** même lorsque la pistache n'apparaît que dans la composition ;
4. tous les tags d'ingrédients rencontrés pour découverte de nouveaux concepts, avec un statut de candidat et une revue prévue ;
5. un rapprochement proposé avec les concepts historiques Google et les bases japonaises, **sans validation automatique des homonymes** ;
6. des vues de données pour **M1/M2/M3/M4/M5**, les provenance/licences, des contrôles qualité et des empreintes SHA-256.

**Test exécuté :** intégration sur **3 000 produits OFF réels déjà collectés** + **12 784** observations Google + **11 680** CAA + **2 538** MEXT ; **intégrité SQLite OK**, vérification des vues M1–M5, **35 liens de co-preuve chocolat Dubaï–pistache** dans le jeu de test. **Le test n'est pas un scan des 4,94 millions de fiches.**

**Condition de clôture du scan complet :** exécution locale de `sillage_global_full_off_v3.py` sur le dump original, contrôle de `off_rows_scanned`, de `BILAN_QA_GLOBAL_V3.json` et du marqueur `.COMPLETED_FULL`. **Ce statut n'était pas disponible à la rédaction du présent compte rendu : ne pas déclarer le FULL terminé ni produire un total final inventé de concepts.**

### 3.3. Contrats de données pour les cinq modules — LIVRÉS COMME INTERFACES

- **M1 — préparation :** concepts, mentions, preuves textuelles, produits, catégories, origine de source, qualité et liens candidates.
- **M2 — classification :** caractéristiques descriptives sans fabriquer les labels `buzz` / `trend`.
- **M3 — prévision :** événements et séries temporelles (déclarations CAA et dates d'enregistrement OFF, correctement distinguées) + historiques Google ; éviter la fuite d'informations postérieures à la date d'observation.
- **M4 — cross-market :** preuves de présence par source et marché ; distinctions `country_declared_in_OFF`, `regulatory_jurisdiction_JP` et `national_food_reference_JP`.
- **M5 — RAG :** fiches documentaires sourcées sur produits et déclarations ; **documents préparés mais indexation et validation métier encore à faire**.

## 4. Modélisation — M3 Forecasting : avancement du groupe

### 4.1. Référence déjà disponible avant la journée (sur Git)

Le groupe disposait de M3 v0.2/v0.3 sur **30 concepts**, **136 séries** et **12 784 observations Google Trends**. Les modèles Last Value, Holt amorti, Ridge Direct et saisonnier ont été comparés sur des découpages chronologiques. **M3 v0.2** a retenu Last Value sur la MAE de sélection (**7,6517**, contre MAE holdout **10,9743**) ; la V0.3 a ajouté des états de dynamique à fenêtres de trois mois, sans modifier les 408 prévisions de la V0.2. Ces résultats sont des **livrables antérieurs**, non une nouvelle collecte de ce jour.

Références Git : `sillage-ml/m3_forecasting/RAPPORT_M3_V02.md`, `RAPPORT_M3_V03_FENETRES.md` et artefacts associés sur `main`.

### 4.2. Prototype avancé et vérifications préparées aujourd'hui — FAIT à l'échelle expérimentale locale

- Développement/conditionnement de benchmarks supplémentaires : **Rolling Mean 3**, **Rolling Trend 3**, HistGradientBoosting original, HistGradientBoosting fondé sur **trois blocs successifs de trois mois**, et mélange convexe des prédictions.
- Les blocs **[t−3,t−1]**, **[t−6,t−4]**, **[t−9,t−7]** fournissent des moyennes, vitesses et accélérations ; ajout de lags (1/2/3/6/12), statistiques roulantes et variables calendaires calculées à partir du passé.
- Séparation **chronologique entraînement / validation / test**. Les coefficients du mélange ont été **choisis sur la validation** (novembre 2024–octobre 2025), puis testés une seule fois sur novembre 2025–octobre 2026.
- Mélange retenu : **60 % Last Value + 40 % HistGradientBoosting trois blocs** ; poids 0 % pour Rolling Mean 3. Modèle ML réajusté sur entraînement + validation avant l'évaluation finale.

| Modèle M3 — test mensuel, horizon 1 mois | MAE | RMSE |
|---|---:|---:|
| **Hybride 60/40** | **9,1779** | **17,0977** |
| Last Value | 9,5895 | 18,4568 |
| ML trois blocs | 9,6564 | 17,1993 |
| ML original | 9,6695 | 17,1405 |
| Seasonal Naive 12 | 14,3425 | 25,3011 |

Échantillon de test : **1 632 prédictions**. Ces métriques portent sur une **prévision à un mois avec actualisation de l'historique observé** ; elles **ne démontrent ni une prévision récursive à 12 semaines, ni la détection précoce d'un buzz**.

- Préparation des scripts d'**inférence**, de vérification de stabilité entre deux exécutions, de contrôle de formule hybride, de rejet de données synthétiques et de catégories concept/pays inconnues ; contrôle logiciel « smoke » réussi sur **un jeu fictif de 564 observations et six séries**. Ce test fictif n'est pas une performance SILLAGE.
- Préparation des scripts de **backtesting multi-périodes** et de QA ; l'exécution décisive du backtest multi-fold sur le CSV réel local reste **à confirmer**.
- Environnement de sérialisation à respecter pour les artefacts de confiance : **Python 3.12 / scikit-learn 1.9.1**. Le modèle sauvegardé était ajusté jusqu'à octobre 2025 ; réentraîner et revalider avant toute utilisation opérationnelle à jour.

**État M3 :** **prototype d'amélioration produit, évalué et audité localement ; intégration inter-modules/déploiement et validation prospective à poursuivre**. Les archives `SILLAGE_M3_Rolling3_Benchmark`, `SILLAGE_M3_FINAL_COMBINE`, `SILLAGE_M3_INFERENCE_FINAL`, `SILLAGE_M3_QA_FINAL` et leurs documentations ont été préparées **hors dépôt**, sans écraser les versions historiques.

## 5. Modélisation — M5 RAG/LLM : travaux Git et comparaison Qwen3.5 / Ministral 3B

### 5.1. Socle RAG et benchmark accessibles sur Git — FAIT

Le dépôt de l’équipe `Hetic-Hackathon-Givaudan-2026-Groupe-22/example-rag` contient :

- un prototype de **retrieval-augmented generation** combinant **Ollama**, embeddings `nomic-embed-text`, **ChromaDB** et API **FastAPI** (`ingest.py`, `rag.py`, `api.py`, `config.py`) ;
- un **corpus fictif de validation technique** `story.txt`, qui ne doit pas être présenté comme un corpus alimentaire Givaudan ;
- `benchmark_ollama.py`, `benchmark_questions.json` et `benchmark_llm.pdf` ;
- **15 questions de test** : 5 factuelles, 5 de raisonnement, 5 portant sur une information absente du corpus ;
- mesures prévues par le script : latence de génération et totale, débit approximatif en tokens/s, couverture des chapitres récupérés, correspondance automatique approximative de mots attendus, champs d'évaluation humaine (exactitude, fidélité aux sources, assertions non étayées), paramètres et environnement ;
- des branches de travail `roua-benchmark-llm`, `rossaina-benchmark-llm`, `jody-benchmark-llm` et `test/ministral-3b` recensées au moment de la revue Git.

### 5.2. Deux pistes d'essai à comparer — Qwen3.5 et Ministral 3B

Les deux familles de LLM sont étudiées pour le même usage M5 : **extraction multilingue des aliments/saveurs/pays/dates**, réponse argumentée à partir de passages retrouvés, refus d'inventer lorsque la source ne contient pas la réponse et coût d'exécution compatible avec l'environnement du groupe.

| Axe de comparaison | Qwen3.5 | Ministral 3B | Constats vérifiables aujourd'hui |
|---|---|---|---|
| Type d'essai | Candidat LLM pour extraction et réponses RAG | Candidat alternatif, autre famille de modèles | **Deux pistes signalées par le groupe** ; protocole de benchmark partagé sur Git |
| Corpus de test Git visible | `story.txt` (fictif) | `story.txt` (fictif) | Le benchmark n'évalue pas encore la qualité sur documents alimentaires réels |
| Exactitude factuelle, raisonnement, absence de réponse | À quantifier sur les 15 questions | À quantifier sur les mêmes 15 questions | Le fichier JSON définit les questions ; le script définit une heuristique, pas un score de vérité humaine |
| Fidélité aux sources / hallucinations | Revue humaine requise | Revue humaine requise | Les champs `manual_*` existent mais aucune synthèse complète des notes n'a pu être vérifiée |
| Latence / débit / matériel | À mesurer sur environnement comparable | À mesurer sur environnement comparable | Comparaison chiffrée **non établie** par les fichiers de résultats consultables |
| Décision de sélection | **Aucune sélection définitive justifiée** | **Aucune sélection définitive justifiée** | Ne pas désigner de gagnant sans CSV de résultats, versions exactes et évaluations humaines |

**Réserve méthodologique vérifiée :** les `config.py` accessibles sur `main` et sur `test/ministral-3b` définissent encore par défaut `LLM_MODEL=qwen2.5:1.5b`. La présence d'une branche nommée « ministral » **ne prouve donc pas à elle seule** qu'un benchmark Ministral 3B a réellement été exécuté et enregistré avec ce modèle. Les résultats effectifs des deux essais, annoncés comme déjà rendus dans le travail d'équipe, doivent être rapprochés de leurs artefacts d'exécution (CSV/JSON, tags exacts, horodatages et environnement) avant d'en tirer un classement.

**Conclusion M5 :** **prototype RAG, protocole et matériel de benchmark sur Git : FAIT**. **Comparaison scientifique finale Qwen3.5 / Ministral 3B et intégration au corpus alimentaire : NON CLÔTURÉES** faute de scores appariés et validés dans les éléments accessibles. Les deux pistes sont mentionnées comme **travaux M5 suivis par le groupe Data**, sans attribuer à ce groupe des expérimentations non vérifiées ni inventer de chiffres.

## 6. Contrôles de qualité, reproductibilité et droits

**Règles respectées pendant les travaux vérifiés :**

- **Zéro suppression silencieuse** des enregistrements ; lignes ambiguës conservées avec statut de revue ; anciennes versions conservées dans des dossiers versionnés.
- **Empreintes SHA-256** et manifestes pour les principales sources et sorties, vérifications d'intégrité SQLite, absence de liens OFF orphelins et contrôles des duplications.
- Distinction impérative entre **produits**, **ingrédients**, **saveurs**, **arômes**, **concepts canoniques**, **liens candidat** et **événements temporels** ; aucune addition trompeuse de volumes hétérogènes.
- Distinction entre **source japonaise** et pays d'origine de l'aliment ; entre **pays déclaré dans OFF** et commercialisation réellement vérifiée ; entre **projet Wikipédia** et pays ; entre **date de fiche OFF**, **date de déclaration CAA**, **commercialisation prévue**, **date de retrait** et **vente réelle**.
- Pas d'invention de labels buzz/trend, de séries absentes, de dates de lancement, de présence sur un marché ni d'indicateurs de ventes.
- **ODbL Open Food Facts** et conditions propres à CAA/MEXT, Google Trends, Wikimedia et autres sources : vérification juridique/redistribution encore nécessaire **avant publication des exports bruts ou entraînement final**. Aucun fichier RAW volumineux ou nouveau modèle entraîné n'est joint au présent CR.

## 7. Prochaines validations et critères de fermeture

**Clôturé pour la journée :** collecte et staging des sources mentionnées, nettoyage et classification des lots existants, base maître V1, enrichissements Japon V2 et OFF V2, tests de fumée du pipeline global V3, préparation/QA du prototype M3 et inspection du protocole Git M5.

**À contrôler explicitement avant d'annoncer la base globale `FULL` finale :**

1. Exécuter `sillage_global_full_off_v3.py` sur **l'export OFF entier sur le poste du groupe**, contrôler `.COMPLETED_FULL`, l'empreinte du dump, les compteurs réels de produits, tags, concepts, associations et pays.
2. Examiner les synonymes, ambiguïtés multilingues, marques et tags génériques ; valider les correspondances concept-source et conserver les mentions non reconnues pour les itérations suivantes.
3. Vérifier la disponibilité à la date étudiée (`as-of`) des informations utilisées pour l'historique, et les droits de redistribution/entraînement.
4. Pour **M3**, effectuer le backtesting multi-périodes complet sur données autorisées, revue de l'interface avec l'équipe et validation prospective adaptée à l'horizon cible.
5. Pour **M5**, réunir les **deux jeux de résultats bruts Qwen3.5 et Ministral 3B** (mêmes questions, même récupération, mêmes paramètres comparables), renseigner les notes humaines et tester ensuite sur des preuves alimentaires réelles SILLAGE.
6. Intégrer la base globale finalisée au dépôt ou au stockage prévu **sans publier de données sensibles, non autorisées ou volumineuses par défaut** ; publier seulement le code, schémas, synthèses d'audit et documentation après revue des droits.

---

## 8. Livrables et références du groupe Data

**Code de collecte, audits et transformations (versions préparées/exécutées localement) :**

`SILLAGE_OFF_BULK_V2`, `SILLAGE_LOCAL_MARKETS_V1`, `sillage_master_setup_v1.py`, `sillage_master_preclean_audit_v1.py`, `sillage_historical_clean_v1.py`, `sillage_historical_review_v2.py`, `sillage_off_clean_v1.py`, `sillage_japan_clean_v1.py`, `sillage_master_build_v1.py`, `sillage_integrated_master_v2.py`, `sillage_build_japan_flavor_v2.py`, `sillage_build_off_flavors_v2.py`, `sillage_global_full_off_v3.py`.

**Livraisons de données et rapports (locaux) :**

- `SILLAGE_DATA_MASTER_V1/` — sources protégées, nettoyages, rapports de QA, base maître SQLite, manifestes.
- `SILLAGE_JAPAN_FLAVORS_GIVAUDAN_V2_2026-11-30.zip` — base japonaise avec sorties M1–M5.
- `SILLAGE_OFF_FLAVORS_GIVAUDAN_V2_2026-11-30.zip` — OFF V2 sur 63 374 produits pilotes, avec sorties M1–M5.
- `SILLAGE_GLOBAL_OFF_JAPON_GOOGLE_V3_KIT_2026-11-30.zip` — script et supports pour générer la base finale à partir du dump complet (mode FULL à confirmer).
- `SILLAGE_M3_PROTOTYPE_FINAL`, `SILLAGE_M3_INFERENCE_FINAL`, `SILLAGE_M3_QA_FINAL` — prototype M3 et contrôles locaux.

**Git d'équipe — référence et anciens résultats :**

- Dépôt : https://github.com/Hetic-Hackathon-Givaudan-2026-Groupe-22/example-rag
- M3 : `sillage-ml/m3_forecasting/RAPPORT_M3_V02.md`, `RAPPORT_M3_V03_FENETRES.md` et artefacts des versions historiques.
- M5 : `benchmark_ollama.py`, `benchmark_questions.json`, `benchmark_llm.pdf`, `sillage-ml/m5_rag_prototype/` ; branches de tests accessibles dans le dépôt.

**Bilan :** le **groupe Data du Groupe 22** a franchi une étape majeure de collecte, structuration, enrichissement aromatique et intégration préparatoire ; les tâches effectivement exécutées sont consignées comme **FAIT**. Les contrôles encore nécessaires pour annoncer un scan intégral OFF et une sélection M5 chiffrée sont explicitement conservés comme **à valider**, afin que ce compte rendu reste reproductible et crédible.

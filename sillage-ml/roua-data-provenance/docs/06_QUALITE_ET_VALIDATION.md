# QA, contrôles réels, anomalies et conditions de passage en release

## Rapports consultables dans ce dépôt

- `qa/OFF_GLOBAL_V3_BILAN_QA_SANITISE.json` — **réel**, scan 4 940 837, SQLite `ok`, candidates non validées.
- `qa/OFF_FLAVORS_V2_QA_SANITISE.json` — **réel**, sous-ensemble 63 374.
- `qa/JAPON_FLAVORS_V2_QA_SANITISE.json` — **réel**, CAA/MEXT et concepts V2.
- `qa/GT150_ASSEMBLAGE_QA_SANITISE.json` — **réel**, assemblage 150 (66 889 lignes, rejets, couverture).
- `qa/GT_NOUVELLES_588_SERIES_COUVERTURE_QA.csv` — **réel**, flags des 588 nouvelles séries.
- `qa/GT150_FINALISATION_TECHNIQUE_CONSOLE.json` — **transcription structurée de la sortie console**, pas substitution à `07_TECHNICAL_QA_REPORT.json` qui doit encore être relu depuis le PC.
- `schemas/SCHEMA_V3_REEL.json` — schéma issu de l'audit lecture seule.

## Anomalies de la base GT150

- Sur 588 nouvelles séries : **512** sans flag, 44 all-zero, 32 incomplètes (dont 10 `<36 mois`) ; éviter d'additionner les catégories qui se recouvrent. 556 séries nouvelles complètes sur 94 mois. Certains couples concept–pays absents.
- **1 637 lignes/cellules rejetées** à la première étape d'assemblage ; consulter les fichiers locaux de rejets pour leurs motifs. Ne pas déclarer toutes les 66 889 observations valides pour CNN.
- Bilan local terminal après finalisation : 724 séries observées ; 636 en `technical pass` (dont 147 concepts représentés), 88 en review ; 59 784 observations admissibles ; 7 105 en review.
- **3 concepts sans série techniquement admissible** dans la revue initiale : `cardamom`, `fig`, `pandan` (à confirmer sur le rapport technique final). Les données brutes demeurent conservées.
- **Valeurs censurées** : 156 valeurs V1 `0.5` signalées dans le nettoyage historique, à ne pas interpréter comme indices exacts.
- **Périmètres Google** : comparaison cinq termes, pays et dates de normalisation distincts ; niveaux non comparables entre lots et générations d'exports.
- **Fuite temporelle potentielle** : les indices 0–100 Google sont renormalisés sur toute la fenêtre, même si le fenêtrage ML est construit sur préfixes.

## Interdictions de la release

1. Pas de labels M2 générés par hypothèse à partir des nouvelles courbes.
2. Pas de remplacement des valeurs `<1` ou manquantes par un zéro inventé ; `ALL_ZERO` ≠ absence certaine de recherches.
3. Pas d'augmentation artificielle de séries indépendantes via chevauchement de fenêtres ; holdout par concept et par période.
4. Pas de chiffre de F1/MAE CNN avant un **vrai** entraînement et une évaluation séparée.
5. Pas de fusion des volumes OFF / CAA / Google / Wikimedia en un même historique temporel comme s'ils mesuraient une variable commune.
6. Pas de vente/affinité/succès commercial inféré automatiquement depuis un nom, une fiche OFF ou une déclaration CAA.
7. Pas de publication des exports RAW sans revue des droits ; pas de dump OFF dans le dépôt.

## Critères de sortie pour Data vers Tech/Product

- **Technique** : intégrité SQLite `ok`, compte et dates conformes, unicité clé série/mois, absence d'artefacts synthétiques, registre des exclusions, manifeste SHA-256, fichiers compatibles et tests de lecture des interfaces M1/M3/M4.
- **Scientifique** : baselines sur même jeu et splits, métriques sur holdout temporel et concept, limites de normalisation explicites, M2 seulement sur labels indépendamment vérifiés.
- **M5** : preuves en contexte, citations valides, absence d'inventions et distinction entre fait et recommandation.
- **GitHub** : dépôt du code/docs/QA non sensible ; publication des bases dérivées seulement après vérification des droits et taille/format adaptés. `release_ready=true` n'est pas automatiquement déduit de `integrity_check=ok`.

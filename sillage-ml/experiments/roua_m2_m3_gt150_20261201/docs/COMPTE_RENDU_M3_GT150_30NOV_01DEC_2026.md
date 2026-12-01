# SILLAGE × Givaudan — Journal des expérimentations M1/M2/M3, 30 novembre → 1er décembre 2026

**Équipe :** G22 / Auralis. **Portée :** expérience Data/ML, distincte du M3 original conservé dans `sillage-ml/m3_forecasting/`.  
**Statut :** reproductibilité partielle. Les exécutions localement rapportées sont documentées ; les scripts du benchmark combiné n'ont pas été fournis en pièce jointe, et sont copiés depuis le PC lors de la publication (voir `PUBLIER_SANS_ECRASER.sh`). Les résultats de CNN ne sont pas encore disponibles.

## 1. Chronologie et identification des versions

| Date / étape | Données | Méthode | Statut |
|---|---|---|---|
| 12 novembre, M3 v0.2/v0.3 historique | 30 concepts, 136 séries, 12 784 observations (2019–2026) | Last Value, autres baselines, fenêtres 3×3 **descriptives** | Expériences historiques déjà déposées, **ne pas modifier** |
| 30 novembre, expérimentation locale combinée | Version locale `SILLAGE_M3_FINAL_COMBINE` (entrée et résultats précis de cette exécution non transmis ici) | 4 baselines + HGB original + HGB trois blocs + blend validation | Code local retrouvé, non publié dans M3 d'origine |
| 1er décembre, GT150 | 150 concepts représentés, 147 techniquement exploitables ; 636 séries, 59 784 observations admissibles | Enrichissement, QA, finalisation technique | Dossier local `SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z` |
| 1er décembre, M1 | GT150 | Détecteur existant | Relance indiquée comme fonctionnelle par l'opératrice ; métriques non transmises |
| 1er décembre, M2 | Ancien RF entraîné sur 30 concepts, appliqué à GT150 | Inférence, pas réentraînement | 114 concepts prédits, 3 exclus ; score non calibré, sans ground truth |
| 1er décembre, M3 benchmark combiné | 636 séries, 59 784 observations | 4 baselines, 2 HGB, blend sélectionné sur validation | Exécuté ; fichiers de métriques et manifeste archivés ici |
| À venir | GT150 | CNN 1D horizon M+1 sur splits identiques, puis M+2/M+3 selon protocole | Code d'essai fourni, **non entraîné** |

## 2. Le M3 original n'est pas la version combinée

L'archive originale `sillage-ml/m3_forecasting/` contient M3 v0.2/v0.3 : la fenêtre glissante de trois blocs A/B/C (trois mois par bloc, avance mensuelle) calcule un **état descriptif**. Elle ne modifie **pas** les prévisions Last Value. Les 408 prévisions originales sont inchangées. Sur l'ancien référentiel, Last Value sélection MAE 7,6517 ; holdout MAE 10,9743. La baseline saisonnière est indiquée comme meilleure sur le holdout ancien (MAE 10,1593). L'ancienne évaluation portait sur M+1/M+2/M+3 à des origines de backtest sélectionnées.

La version **locale combinée du 30 novembre** ajoute `HistGradientBoostingRegressor`, une variante `ml_original` à 14 variables, une variante `ml_three_blocks` à 22 variables, et `validation_blend`. Les quatre références sont `last_value`, `seasonal_naive_12`, `roll_mean_3`, `rolling_trend_3`. Le script retrouvé est `SILLAGE_M3_FINAL_COMBINE/SILLAGE_M3_FINAL_COMBINE/benchmark_m3_combine.py`; son code exact doit être copié depuis le PC, pas réécrit approximativement.

## 3. Différence du 1er décembre : GT150 et nouveau protocole

- Source : `02_M3_M4_SERIES_94MOIS_TECH_PASS.csv`, SHA-256 : `c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13`.
- 59 784 lignes retenues, aucune ligne synthétique selon le manifeste.
- Découpage communiqué : train 36 888, validation 7 632, test 7 632 ; validation 2024-11 à 2025-10, test 2025-11 à 2026-10. Les effectifs de train correspondent aux exemples construits par le benchmark, pas à une validation de l'existence de 636 séries indépendantes.
- **Horizon du nouveau benchmark = M+1**, avec mise à jour des lags à partir de l'observation réelle t−1 ; il ne s'agit **pas** d'une prévision récursive à trois mois. Le modèle est réajusté sur train + validation avant le test ; sélection des poids du blend sur validation uniquement.
- Deux HGB : `ml_original` (14 variables, lags, moyennes/écarts types, saisonnalité), `ml_three_blocks` (+8 variables sur trois blocs, vitesses, accélération et ratios).

### Résultats validation (636 × 12 = 7 632 prédictions)

| Modèle | MAE | RMSE |
|---|---:|---:|
| validation_blend | **3,5893** | 7,2062 |
| ml_original | 3,6031 | 7,1408 |
| ml_three_blocks | 3,6045 | 7,1316 |
| last_value | 3,9197 | 8,7046 |
| roll_mean_3 | 4,3362 | 8,8521 |
| seasonal_naive_12 | 4,9670 | 10,9467 |
| rolling_trend_3 | 5,3812 | 11,2759 |

### Résultats test (636 × 12 = 7 632 prédictions)

| Modèle | MAE | RMSE |
|---|---:|---:|
| validation_blend | **6,9880** | **13,3781** |
| ml_original | 7,1672 | 13,6312 |
| ml_three_blocks | 7,2056 | 13,6953 |
| last_value | 7,4089 | 14,8813 |
| roll_mean_3 | 8,3281 | 15,0808 |
| rolling_trend_3 | 9,8475 | 18,6119 |
| seasonal_naive_12 | 10,4870 | 19,6103 |

Le blend retenu sur la validation combine **0,8 × HGB original + 0,2 × Last Value** (poids `roll_mean_3` : 0). Sur le test, l'amélioration de MAE contre Last Value est `(7,408936−6,988022)/7,408936` = **5,68 %** ; contre HGB original = **2,50 %**. Une amélioration moyenne ne signifie pas que le blend gagne sur chaque couple aliment/pays. La MAE du blend augmente de 3,5893 à 6,9880 entre validation et test ; ces périodes peuvent avoir des difficultés différentes.

### Comparaison « hier / aujourd'hui » : attention aux chiffres

Ne **pas** interpréter 10,9743 (holdout ancien) vers 6,9880 (test GT150) comme un gain de précision d'environ 36 % : les populations, les périodes et surtout **les horizons évalués ne sont pas identiques**. L'effet du nouvel algorithme ne peut pas être isolé sans rejouer ancienne et nouvelle méthode sur la **même** cohorte et les mêmes origines/horizons. Les résultats exacts de la version combinée exécutée **le 30 novembre** ne figuraient pas dans les pièces transmises ; les ajouter après vérification des anciens artefacts, sans inventer de chiffre.

## 4. M2 et M1 : état réel

M2 historique : 22/22 tests exécutés après restauration locale de trois CSV exclus du dépôt public. Référence de 30 sujets, Leave-One-Topic-Out rétrospectif : RF 29/30, F1 macro 0,96663 ; logistique 28/30 ; XGBoost 27/30. Les labels historiques ne sont pas vérifiés indépendamment (pistache provisoire) et les indices Google Trends ont des fenêtres de normalisation différentes. Le modèle a ensuite produit **114 inférences exploratoires** sur de nouveaux concepts GT150 ; trois groupes exclus. **Ce n'est pas un nouveau réentraînement supervisé.** Les scores `score_tendance_non_calibre` ne sont pas des probabilités métier fiables.

M1 : nouvelle exécution GT150 rapportée comme fonctionnelle, mais ses métriques/artefacts ne sont pas joints. Ne pas affirmer un nouveau nombre d'alertes M1.

## 5. Risques et limites

1. Indices Google Trends 0–100 relatifs à des requêtes, pays, groupes de termes et fenêtres de normalisation distincts. Une normalisation calculée sur 2019–2026 peut refléter indirectement des mois futurs à chaque origine de backtest.
2. Le benchmark est chronologique au niveau des valeurs observées, mais les fenêtres de normalisation historiques empêchent de parler de validation prospective complète.
3. Une seule période de holdout ; pas encore de backtesting exhaustif walk-forward avec réentraînement périodique.
4. Les codes de pays/concepts utilisés comme catégories ordinales impliquent une approximation dans le modèle local.
5. `prediction_test.csv` (si publié séparément après revue des droits) contient des valeurs et estimations issues de Google Trends ; ne pas assimiler ces observations à des ventes ni publier automatiquement les RAW.
6. Les 636 séries ne représentent pas 636 expériences indépendantes. Comparaison par concept et marché et incertitude agrégée restent à approfondir.
7. `M+2/M+3` doit être évalué avec les mêmes horizons et informations disponibles, non par un CNN avantagé par l'actualisation des valeurs futures.

## 6. Protocole CNN 1D envisagé

- Fenêtre d'entrée 24 mois et cible M+1 ; PyTorch, sortie scalaire, sélection de l'époque d'arrêt sur validation.
- Même calendrier train / validation / test que le benchmark M3 combiné ; mêmes couples `topic_id, country_iso2, date`, jointure avec vérification un-à-un des lignes de test.
- Test utilisé **une seule fois** pour comparer les candidats déjà sélectionnés, jamais pour ajuster architecture, hyperparamètres ou ensembling.
- Conserver `cnn_training_history.csv`, `cnn_predictions_test_aligned.csv`, `cnn_vs_baseline_test.csv`, `cnn_manifest.json`, `cnn_1d_state_dict.pt` après exécution effective.
- **Pas encore de résultat de CNN** dans ce dépôt. Le script est une proposition expérimentale non exécutée sur l'ordinateur local dans cet échange.

## 7. Reproduction et traçabilité

Le dossier frère `code/` reçoit des **copies byte-for-byte des scripts originaux locaux** via `PUBLIER_SANS_ECRASER.sh`, jamais une réécriture des sources : `benchmark_m3_combine.py`, `benchmark_m3_rolling3.py`, et `sillage_m2_gt150_inference.py` si présent. Le script CNN fourni est archivé séparément. Le manifest original `results/m3_gt150/manifest_final.json` identifie l'entrée, versions de Python/pandas/numpy/sklearn, features, découpage, décision de blend et limites. Les métriques CSV ci-jointes sont des sorties réelles fournies par l'utilisatrice. Les modèles `.joblib` et prédictions détaillées sont **conservés localement** et publiables séparément après revue de taille, droits et contenu.

**Préservation :** aucune suppression, aucun remplacement du M3 original `sillage-ml/m3_forecasting/`, ni du dossier historique de provenance `sillage-ml/roua-data-provenance/`. Publication sous un **nouveau sous-dossier** et une **nouvelle branche**, via `git add` ciblé, sans `--force`.

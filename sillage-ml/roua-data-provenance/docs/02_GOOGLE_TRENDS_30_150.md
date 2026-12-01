# Google Trends — protocole complet 30 → 150 concepts, FR/US/JP/KR/AE

## A. Ce qui existait avant extension

V1 historique **figée** : 30 concepts, 136 séries mensuelles `topic_id × country_iso2`, 12 784 observations, janvier 2019–octobre 2026. 14 combinaisons manquantes parmi 30 × 5. Indices 0–100 issus de périmètres de normalisation historiques hétérogènes ; ne pas les réécrire pour agrandir artificiellement la collecte.

## B. Premier lot de 60

Fichier source `SILLAGE_GT_V2_PLUS_60_2026-12-01` : lexique OFF/Japon candidat, 60 sujets uniques non dupliqués, plan de 300 recherches terme × marché. `sillage_gt_v2_plus60.py collect --root . --max-series 5` : test de `pytrends` (client non officiel) sur 5 séries de `black_sesame` ; 94 mois par série. Une tentative supplémentaire s'arrête sur `429 Too Many Requests` vers le sujet `kefir` / `KR`. Ne pas contourner le blocage, utiliser la voie manuelle de l'interface officielle. `assemble` intermédiaire : 35 concepts, 14 946 observations (12 784 + 2 162), 23 nouvelles séries.

## C. Deuxième lot de 60 et cible 150

Génération d'un **registre de 150 sujets distincts** : 30 V1 + 60 premier lot + 60 deuxième lot ; au moment de préparer les exports manuels, 115 sujets manquaient encore dans les historiques. Les artefacts versionnés sont dans `catalogues/` : registre, liste des 115, plan `04_PLAN_EXPORT_COMPARAISON_5_TERMES.csv`, mapping exact colonnes→concepts, `TABLEAU_LIENS_EXPORTS.html`.

Pour **un marché**, 115/5 = **23 groupes de cinq termes**. Pour cinq marchés, 115 exports planifiés au maximum. La technique réduit le nombre d'exports manuels, mais les données sont **normalisées par groupe** ; une série rare peut rester à zéro du fait des termes dominants. Cette méthode n'est donc pas équivalente à 115 requêtes individuelles.

## D. Manuel + automatisation locale (étapes exactes)

1. Depuis `TABLEAU_LIENS_EXPORTS.html`, sélectionner un marché **US, FR, JP, KR ou AE** et ouvrir `US_001`, etc. Les liens Google Trends Explore chargent **cinq termes** ; vérifier dans l'interface pays, période 2019-01–2026-10 et liste exacte de termes.
2. Télécharger uniquement **Évolution de l'intérêt dans le temps** en CSV. Le navigateur l'enregistre généralement en `multiTimeline.csv`, `multiTimeline (1).csv` ou variante numérotée.
3. Dans un deuxième Git Bash, lancer (avec l'arborescence originale du kit dans `Givaudan`) :

```bash
cd /c/Users/chadh/Projects/Givaudan
py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_auto_import_downloads.py --market US --watch
```

4. Le script **ne fait aucune extraction Internet** : il surveille les téléchargements, compare les **cinq noms de colonnes** attendus, refuse les lots non reconnaissables et **copie** les fichiers vers `raw_batches/US/GT_BATCH__US__001.csv`, etc. Le CSV brut téléchargé reste intact. L'option `--once` classe les fichiers déjà présents sans surveillance. `IMPORTÉ` signifie classé localement, **pas QA scientifique validé**.
5. Vérifier `IMPORTÉ` pour chaque lot puis seulement passer au suivant. **Ctrl+C** arrête `--watch` ; relancer en changeant `--market FR`, puis `JP`, `KR`, `AE` selon les exports. Lorsque le pays n'est pas identifié dans l'en-tête, le flag de marché provient de la sélection utilisateur et **doit être vérifié visuellement** dans l'interface.
6. Assembler **sans modifier les sources** :

```bash
py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_150_batch_import.py assemble --root .
```

L'importeur vérifie l'identité exacte des cinq termes, 94 mois ciblés, la fréquence, valeurs 0–100, rejets censurés `<1`, doublons, hash des entrées, scope de normalisation ; produit un nouveau dossier horodaté. Il **n'invente pas** de valeurs pour des mois manquants.

## E. Assemblages réellement exécutés

| Dossier | État observé | Concepts | Lignes |
|---|---|---:|---:|
| `ASSEMBLAGE_20261201T092410Z` | Collecte single partielle | 35 | 14 946 |
| `ASSEMBLAGE_20261201T100118Z` | Avant imports des lots groupés | 35 | 14 946 |
| `ASSEMBLAGE_20261201T110128Z` | 23 téléchargements US puis import | 141 | 23 972 |
| `ASSEMBLAGE_20261201T112908Z` | Après tous les marchés | **150** | **66 889** |

Bilan final `07_BILAN_QA.json` : **23 single CSV + 114 batch CSV** traités ; 54 105 nouvelles observations, 12 784 conservées ; 588 nouvelles séries représentées ; 556 d'entre elles complètes à 94 mois ; **1 637 rejets**, 0 ligne candidate en doublon ignorée. 588 nouvelles séries + 136 historiques = 724 séries ; 150 concepts présents n'implique pas 750 séries effectives.

## F. Finalisation de la base technique

```bash
py -3.12 SILLAGE_GT150_FINALISATION_SAFE_2026-12-01/sillage_gt150_finaliser.py \
  --root . --assembly SILLAGE_GT_150_RUNS/ASSEMBLAGE_20261201T112908Z
```

Exécution confirmée par console dans `GT150_TECH_20261201T115640Z` : SQLite dérivée `sillage_gt150_tech_curated.sqlite` intègre ; **147 concepts techniquement admissibles**, **636 séries admissibles** et **59 784 observations admissibles**, **88 séries/7 105 observations en revue**. Toutes les 66 889 observations conservées en tables et fichiers séparés. Fichiers CSV : séries M3/M4 94 mois, format long M1, séries QA et lignes mises en revue.

Le rapport final complet `07_TECHNICAL_QA_REPORT.json` n'a pas été téléversé dans cette conversation ; l'effectif technique ici provient de la **sortie console**. Aucune preuve que ces séries soient entraînées/évaluées sur CNN dans cette release.

## G. Protocole scientifique non négociable

- `normalization_scope_id` doit être gardé par série et par lot. Pas de comparaison brute 0–100 entre lots/pays différents.
- Les 30 anciens historiques n'ont pas nécessairement la même fenêtre de normalisation que les nouvelles séries.
- Les exports de 5 termes peuvent **écraser les petits signaux** (all-zero et censures à revoir).
- Google Trends `0` ne signifie pas zéro recherches ; `<1` n'est pas une mesure exactement égale à 0.5.
- Les normalisations sur l'ensemble 2019–2026 peuvent dépendre du maximum futur : risque de fuite rétrospective dans un test « à date T ».
- Pour un CNN, fenêtres glissantes et augmentation artificielle du nombre d'exemples n'impliquent pas autant d'observations indépendantes ; test chronologique + holdout par concept recommandé.
- M2 a besoin de **labels buzz/durable indépendants**, les 120 nouveaux sujets ne constituent pas automatiquement 120 labels.

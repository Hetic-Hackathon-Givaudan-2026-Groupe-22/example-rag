# Reproduction des étapes sur Windows / Git Bash

**Racine locale initiale :** `C:\Users\chadh\Projects\Givaudan`. Les scripts archivés dans ce dépôt sont des **copies de provenance** ; les commandes ci-dessous utilisent les dossiers opérationnels d'origine, car les chemins d'entrée sont propres aux scripts. Éviter d'exécuter de nouveau le scan global OFF complet s'il n'y a pas de besoin de validation supplémentaire.

## A. Archiver les sources et construire les bases initiales

- Scripts originaux conservés dans `scripts/master/`, `scripts/off/`, `scripts/japan/`.
- Les commandes et options exactes sont données dans les README des kits originaux : `SILLAGE_DATA_MASTER_SETUP_2026-11-30.zip`, `SILLAGE_HISTORICAL_CLEAN_V1_2026-11-30.zip`, `SILLAGE_HISTORICAL_REVIEW_V2_2026-11-30.zip`, `SILLAGE_MASTER_BUILD_V1_2026-11-30.zip`, `SILLAGE_OFF_FLAVORS_GIVAUDAN_V2_2026-11-30.zip`, `SILLAGE_JAPAN_FLAVORS_GIVAUDAN_V2_2026-11-30.zip`. **Ne pas promettre qu'un script copié s'exécute sur un dépôt neuf sans ses données d'entrée.**

## B. Global OFF — commande originale exécutée le 30/11

```bash
cd /c/Users/chadh/Projects/Givaudan
py -3.12 SILLAGE_DATA_MASTER_V1/tools/sillage_global_full_off_v3.py
```

Cette commande parcourt l'archive OFF locale et nécessite de l'espace disque ; **ne pas la relancer pour la publication**. Résultat existant : `SILLAGE_DATA_MASTER_V1/04_master/global_v3/FULL_20261130T203902205727Z_bdf285/sillage_global_evidence_v3.sqlite`, bilan `BILAN_QA_GLOBAL_V3.json` et `sqlite_integrity=ok`.

## C. Lot Google de +60 et limitation de l'automatisation réseau

```bash
py -3.12 -m pip install pytrends
py -3.12 SILLAGE_GT_V2_PLUS_60_2026-12-01/sillage_gt_v2_plus60.py collect --root . --max-series 5
```

Le lancement suivant a rencontré `429`; **ne pas contourner ni relancer massivement**. La suite a utilisé l'export Google Trends Explore **manuel et autorisé**, avec script d'organisation **local**.

## D. Surveillance des CSV téléchargés — cinq marchés

```bash
py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_auto_import_downloads.py --market US --watch
# Ctrl+C après les exports, puis répéter en remplaçant US par FR / JP / KR / AE
```

Le fichier `TABLEAU_LIENS_EXPORTS.html` contient 23 groupes de cinq termes par marché ; exporter **Évolution de l'intérêt dans le temps**, conserver `multiTimeline.csv` tel quel ; la surveillance reconnaît le groupe de cinq termes, **copie** sous `GT_BATCH__<MARCHE>__<NNN>.csv` ; aucun téléchargement réseau n'est effectué par ce script. Ne pas télécharger en parallèle un lot dont le pays/les termes pourraient être ambigus.

## E. Assemblage final déjà fait — ne pas recommencer par défaut

```bash
py -3.12 SILLAGE_GT_150_LOT_115_2026-12-01/sillage_gt_150_batch_import.py assemble --root .
```

Dossier existant : `SILLAGE_GT_150_RUNS/ASSEMBLAGE_20261201T112908Z` ; 150 concepts, 66 889 observations. Le statut de l'assemblage était `CANDIDATE_NOT_RELEASE_READY`.

## F. Filtrage technique déjà fait

```bash
py -3.12 SILLAGE_GT150_FINALISATION_SAFE_2026-12-01/sillage_gt150_finaliser.py \
  --root . --assembly SILLAGE_GT_150_RUNS/ASSEMBLAGE_20261201T112908Z
```

Dossier de sortie existant : `SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z`. Contenu attendu : SQLite dérivée, `csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv`, `csv/03_M1_LONG_TECH_PASS.csv`, `csv/04_SERIES_QUALITY_AUDIT.csv`, `07_TECHNICAL_QA_REPORT.json`, manifestes SHA. La commande a **déjà** été exécutée sur PC avec intégrité SQLite `ok` ; ne pas la relancer sans nécessité.

## G. Vérification locale de l'existence des bases (lecture seule)

```bash
cd /c/Users/chadh/Projects/Givaudan
ls SILLAGE_DATA_MASTER_V1/04_master/global_v3/FULL_20261130T203902205727Z_bdf285/
ls SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z/
```

Utiliser `sqlite3` ou un script Python en `mode=ro` pour vérifier les tables ; ne pas publier ces bases SQLite sur un dépôt public sans examen des droits ni vérifier leur taille.

## H. Publication GitHub individuelle

À la racine du pack téléchargé, exécuter `bash publier_sur_github_roua.sh` : clone **isolé**, crée une branche `docs/roua-data-provenance-2026-12-01`, copie uniquement `GIT_SUBTREE/sillage-ml/roua-data-provenance/`, configure l'auteur Git **Roua Cherni** et son adresse GitHub no-reply rattachée au compte `ROUA27`, puis commit/push. Le script refuse un clone réutilisé et ne touche pas à l'arbre de travail Data. Une pull request peut ensuite être ouverte depuis GitHub ; aucun merge n'est fait automatiquement.

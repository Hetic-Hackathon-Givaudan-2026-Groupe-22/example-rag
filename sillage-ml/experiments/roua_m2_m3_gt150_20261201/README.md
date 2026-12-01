# Expériences GT150 — branche additive G22 / Auralis

Ce répertoire **n'est pas un remplacement de** `sillage-ml/m3_forecasting` : le M3 original demeure inchangé. Lire [le rapport détaillé](docs/COMPTE_RENDU_M3_GT150_30NOV_01DEC_2026.md).

- `results/m3_gt150/` : métriques et manifeste exécutés le 1er décembre 2026.
- `code/` : script CNN non exécuté ; les scripts exacts du benchmark combiné, du rolling benchmark et de l'inférence M2 sont copiés **depuis le PC Windows**, avant commit, par la procédure d'envoi.
- Les données RAW, les modèles joblib et les prédictions ligne par ligne ne sont pas ajoutés automatiquement à un dépôt public ; consulter les conditions de licence et le dossier local source.

Reproduction locale du benchmark historique GT150 (après préparation des 59 784 observations admissibles) :

```bash
py -3.12 code/benchmark_m3_combine.py \
 --input /chemin/vers/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv \
 --out /nouveau/dossier/artefacts \
 --date-col period_start --value-col value \
 --group-cols topic_id,country_iso2 \
 --validation-months 12 --test-months 12 --synthetic-policy require-real
```

Ne pas prétendre que ces commandes fonctionnent sans installation des dépendances et sans les fichiers locaux. Vérifier les sources et SHA avant relance.

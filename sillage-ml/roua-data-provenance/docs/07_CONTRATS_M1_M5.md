# Contrats des modules et architecture de restitution

## Architecture proposée à Tech

Un seul backend FastAPI, **un seul Swagger `/docs`**, et trois blocs fonctionnels sous un orchestrateur central : (1) **M1/M2/M3**, (2) **M4**, (3) **M5**. Ce sont des **responsabilités logiques**, pas forcément trois processus/LLM indépendants. Une panne M5 ne doit pas supprimer les résultats déjà disponibles de M1–M4. Le contrat `POST /api/v1/analyze` reste une **proposition d'intégration**, pas un endpoint déjà déployé par cette livraison.

## M1 — Détection de hausse d'attention

Entrée CSV long issue de la release GT150 : `ingredient`, `country`, `date`, `source`, `metric`, `value`, `normalization_scope`, `is_synthetic`, `source_url`. Contrôler `quality_status` avant exécution. Le détecteur actuel est **statistique**, pas supervisé : plus de données servent à recalculer et évaluer les signaux, pas à affirmer qu'il a été réentraîné. Conserver la baseline 30 sujets.

## M2 — Classification buzz vs durable

Modèle historique expérimental Random Forest comparé à logistic regression et XGBoost sur ~30 sujets, avec labels dont la pistache reste provisoire et features rétrospectives. Les 120 nouveaux concepts Google Trends sont **non étiquetés**. Aucun réentraînement supervisé valide de 150 exemples ne peut être revendiqué sans revue indépendante des labels et sans protocole temporel à date T.

## M3 — Forecasting

- Référence actuelle : **Last Value**, horizons M+1, M+2, M+3 ; évolution v0.3 : fenêtres glissantes descriptives.
- Plan expérimental de l'équipe : **Last Value → fenêtrage → remplacer le candidat HistGradientBoosting par un CNN 1D → comparaison**, en conservant HGB comme comparateur historique et les mêmes splits/horizons.
- Entrée GT150 : `02_M3_M4_SERIES_94MOIS_TECH_PASS.csv` (fichier local généré), 636 séries admissibles techniquement selon console. Ce **n'est pas** un résultat d'entraînement CNN.
- Risques : peu d'observations indépendantes par sujet, fenêtres fortement corrélées, normalisation Google rétrospective, all-zero et petits marchés. Test temporel puis test par sujets non vus, MAE/RMSE/biais selon horizon.

## M4 — Chronologie cross-market

Entrée Google Trends par concept, marché et mois, en comparant **dates de hausses confirmées** dans chaque pays, pas niveaux de recherche bruts entre pays. OFF peut préciser la **présence de produits déclarée**, CAA la **présence de déclarations japonaises** ; ni l'un ni l'autre ne prouve une propagation causale ou une vente observée.

## M5 — RAG et recommandations exploratoires

Recherche ciblée dans la grande base OFF V3 et les données CAA/MEXT pour le concept détecté ; extraction de fiches, ingrédients déclarés, noms, types de preuves, dates et références, complétée des sorties **effectivement calculées** M1–M4. Le LLM restitue : (a) résultats factuels cités, (b) limites, (c) idées de combinaison/innovation Givaudan explicitement étiquetées *hypothèses créatives*. Pas d'entraînement sur des articles non autorisés, pas de confirmation d'arômes non présents, pas d'indexation vectorielle massive nécessaire pour la démo.

## Exemple de contrat JSON **proposé — schéma fictif, pas réponse réelle**

```json
{
  "concept_id": "dubai_chocolate",
  "market": "FR",
  "as_of_date": "2026-10-01",
  "m1": {"status": "not_computed"},
  "m2": {"status": "label_not_validated"},
  "m3": {"status": "not_computed"},
  "m4": {"status": "not_computed"},
  "m5": {"status": "not_indexed", "evidence": [], "recommendations": []},
  "data_version": "GT150_TECH_20261201T115640Z",
  "sources": []
}
```

L'exemple ne contient **aucune performance ou recommandation inventée**. La disponibilité effective des endpoints est à vérifier par l'équipe Tech.

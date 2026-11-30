# Test ministral-3b sur le prototype M5 RAG

Pipeline M5 reproduit : nomic-embed-text, cosinus top 4, chunks ~800 caractères, température 0.2 (seed 42), SYSTEM_PROMPT de `config.py`. 15 questions de `benchmark_questions.json` (racine du dépôt), notées avec les règles de `approx_match`.

| Modèle | Factuelles | Raisonnement | Info absente | Total | Latence moy. |
|---|---|---|---|---|---|
| ministral-3:3b-instruct-2512-q4_K_M | 4/5 | 2/5 | 3/5 | 9/15 | 17,8 s |
| qwen2.5:1.5b (référence actuelle) | 4/5 | 3/5 | 0/5 | 7/15 | 8,7 s |
| qwen3.5:4b-q4_K_M | 4/5 | 3/5 | 5/5 | 12/15 | 34,9 s |

## Remarques
- F05 échoue pour les 3 modèles alors que tous répondent « cœur » : la normalisation ne convertit pas « œ » en « oe ». Corrigé : 10 / 8 / 13 sur 15. Correctif proposé dans `approx_match` : `.replace("œ", "oe")`.
- R03 : le retrieval ne remonte pas les chapitres 5 et 6, aucun modèle ne peut répondre (retrieval OK sur 9/10 questions).
- ministral : ajoute des détails absents du texte (R02, R05, fin de A05) ; A02 juste mais formulation « ne parle pas de » absente de la liste des signaux.
- qwen2.5 : invente sur toutes les questions d'info absente (ex. « la mère de Léo s'appelle Éclair »).
- Test sur une histoire fictive : ne prouve rien sur des documents Givaudan.

Détail des 45 réponses : `bench_ministral3b_m5.json`.

# Démonstration du prototype – Swagger M2 (Sillage)

Vidéo : [demo_swagger_M2_sillage.mp4](demo_swagger_M2_sillage.mp4) (3 min 50)

Capture d'écran du Swagger du service M2 (classification buzz / tendance durable), lancé en local (`uvicorn sillage_v2.api:app --port 8004`) sur de vraies séries Google Trends 2019-2026 (5 pays). Pour chaque appel, la vidéo montre la requête (corps JSON, commande curl, URL) puis la réponse du serveur (code HTTP et corps).

| # | Requête | Résultat observé |
|---|---|---|
| 1 | `GET /v2/health` | 200 : modèle chargé, 30 cas de référence |
| 2 | `GET /v2/model` | 200 : Random Forest, 7 variables, évaluation leave-one-topic-out, avertissement « ne prédit pas la durabilité future » |
| 3 | `GET /v2/metrics` | 200 : 29/30, F1 macro 0,967 (M2 V2) |
| 4 | `GET /v2/references` | 200 : les 30 cas de référence et leurs labels provisoires |
| 5 | `POST /v2/predict`, kimchi (hors entraînement) | 200 : tendance, score 0,9975 |
| 6 | `POST /v2/predict`, sushi bake (hors entraînement) | 200 : buzz, score 0,0 |
| 7 | `POST /v2/predict`, tteokbokki (hors entraînement) | 200 : tendance, score 1,0 |
| 8 | `POST /v2/predict`, unicorn latte (hors entraînement) | 200 : buzz, score 0,0 |
| 9 | `POST /v2/predict`, série « WORLD » | 400 : refusée, ce n'est pas un pays |
| 10 | `POST /v2/predict`, hot cocoa bomb (un seul pays exploitable) | 422 : séries insuffisantes |
| 11 | `GET /v2/cases?topic_id=dalgona_coffee` | 200 : score hors échantillon, buzz, correct |
| 12 | `GET /v2/cases?topic_id=matcha` | 200 : score hors échantillon, tendance, correct |

Limites : l'orchestrateur unique (M1 à M5) n'est pas encore livré ; la vidéo présente M2 V2 (M2 V4.3 n'est pas encore exposé en API). Sur les 29 cas exploitables du lot 2, 27 sont en accord avec les labels provisoires (erreurs : chili crisp et cold foam).

Relancer l'enregistrement : API lancée sur le port 8004, puis `xvfb-run python docs/demo/record_demo.py` (Playwright + Chrome ; fichiers JSON du lot 2 en entrée).

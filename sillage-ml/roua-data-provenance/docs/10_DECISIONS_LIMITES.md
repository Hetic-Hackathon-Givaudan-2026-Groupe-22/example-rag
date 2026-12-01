# Décisions de périmètre et limites scientifiques

## Décisions prises en cours d'étude

- **Le module temporel cherche une hausse d'intérêt, pas une hausse des ventes.** Sans données transactionnelles, aucun chiffre de vente ne peut être inféré.
- **150 concepts GT** plutôt que seulement 30 pour diversifier l'expérience temporelle CNN ; 150 concepts présents dans les données ne garantissent pas 150 labels M2, ni cinq séries complètes par concept.
- **M3** conserve Last Value et fenêtrage glissant ; un CNN 1D doit être comparé à HistGradientBoosting sur mêmes jeux et splits. Un meilleur réseau ne peut être revendiqué avant évaluation hors-échantillon.
- **Open Food Facts + CAA/MEXT** servent d'abord de **bibliothèque de preuves pour M5**, et de contexte marché documentaire pour M4, non de courbes de ventes artificielles.
- **Détection automatique des arômes signature** et qualification manuelle de millions de tags reportées : elles nécessitent une recherche et une validation métier disproportionnées pour la deadline. Aucune donnée collectée n'est détruite.
- **YouTube API / TikTok** : investigués antérieurement, non intégrés dans le dataset temporel d'entraînement de cette livraison.
- **Un Swagger central pour Tech**, trois blocs logiques M1–M3 / M4 / M5 ; le point d'entrée API principal et l'architecture de déploiement restent des **propositions**, pas une preuve de livraison logicielle.

## Risques maintenus ouverts

- Contenu OFF et japon multilingue : synonymes, faux positifs, taxonomies génériques, pays déclarés, dates administratives et ambiguïtés sémantiques.
- Google Trends : comparaison de cinq termes et normalisation inter-lots, zéro de faible signal, requêtes en langues locales parfois non équivalentes, historique indexé sur toute la période future.
- M2 : référentiel d'environ 30 concepts et labels provisoires, notamment pistache ; validation temporelle prospective insuffisante.
- M3 : nombre effectif de séries indépendantes inférieur au nombre de fenêtres glissantes ; aucune garantie de gain avec un CNN.
- M4 : corrélation et ordre des premiers signaux ne démontrent pas une diffusion causale ni une origine géographique de l'aliment.
- M5 : besoin de citations exactes et vérification que les suggestions créatives ne se transforment pas en affirmations non fondées.
- Partage externe : vérifier les conditions de réutilisation de chaque dataset et les droits de données combinées.

## Définition d'une livraison honnête

Le dossier présent est **terminé comme documentation/provenance technique**. La couche **GT150 technique** est créée ; **l'entraînement révisé des modèles et le déploiement Product/Tech restent des chantiers distincts**. Ne pas confondre ce commit avec une version de production ou un résultat de benchmark CNN.

# Chronologie Data — lundi 30/11/2026 à mardi 01/12/2026

**Journal rédigé pour publication personnelle de Roua Cherni (@ROUA27).** Les phases sont ordonnées à partir des artefacts, des QA et des commandes exécutées ; seules les heures présentes dans les chemins/rapports sont précisées. Ce document ne réattribue pas les contributions historiques déjà réalisées par d'autres membres des modèles.

## Lundi 30 novembre — stabiliser les sources existantes

1. **Inventaire et sauvegarde** des sources locales dans `SILLAGE_DATA_MASTER_V1` : 36 fichiers au démarrage, SHA-256, répertoires originaux / copies / staging / clean / master. Le dump OFF et les données japonaises demeurent séparés. Scripts `sillage_master_setup_v1.py`, `sillage_master_preclean_audit_v1.py`.
2. **Nettoyage historique** : Google Trends initial à 30 concepts, 136 séries pays, 12 784 observations mensuelles de 2019-01 à 2026-10. Wikimedia : 11 776 observations 2019–2026 conservées ; versions historiques et cas linguistiques classés séparément. Les 156 indices inférieurs à 1 restent des cas censurés/à revoir, pas des zéros inventés. Scripts `sillage_historical_clean_v1.py`, `sillage_historical_review_v2.py`.
3. **OFF pilote** : lecture du dump compressé, filtrage autour de 20 concepts initiaux, 63 374 produits uniques retenus (65 150 liens). Nettoyage produits/codes-barres/liens, puis `Flavors V2` sur ce **sous-ensemble** : 207 concepts recherchés, 200 retrouvés, 276 058 liens produit–concept et 22 576 co-mentions dans les noms. Les ingrédients et saveurs restent des preuves textuelles candidates.
4. **Japon CAA + MEXT** : import des dix CSV CAA officiels distincts (11 680 déclarations) et de la référence alimentaire MEXT (2 538 codes). Enrichissement `Japan Flavors V2`, 982 concepts candidats, 29 tables japonaises intégrables.
5. **Première base maître SQLite** : jointure d'index et de preuves OFF/GT/Wikimedia/Japon sans écraser les originaux ; intégrité SQLite contrôlée.
6. **Global V3** : script `sillage_global_full_off_v3.py` ; test sur 3 000 fiches OFF antérieures + vraie base Japon/GT (35 copreuves chocolat Dubaï–pistache dans le test, non représentatives du dump complet). Puis exécution locale sur le **dump entier** le soir. Le bilan `BILAN_QA_GLOBAL_V3.json` confirme **4 940 837 fiches lues** et `sqlite_integrity=ok` ; 2 305 605 produits avec au moins un hit du lexique, 2 035 190 tags ingrédients distincts, 32 528 862 liens produit–tag et 1 096 concepts aromatiques candidats, tous non validés sémantiquement.
7. **Compte rendu collectif Data** : rapport technique partagé sur une branche GitHub le 30/11. Cette publication personnelle conserve un historique distinct et met à jour les résultats V3 effectivement terminés (l'ancien CR décrivait encore V3 comme en préparation).

## Mardi 1er décembre — audit OFF/Japon et extension Google Trends

1. **Audit en lecture seule de V3** : `SILLAGE_AUDIT_V3_20261201T080727Z.zip` généré sur le PC ; échantillons produit–saveur, paires d'ingrédients, collisions d'alias, schéma SQL réel, correspondances Google à revoir. Conclusions : risques de faux positifs, dates OFF ≠ lancements, CAA ≠ ventes ; pas de réentraînement M2 à partir des 1 096 candidats.
2. **Arbitrage métier** : reporter la classification automatique de millions d'ingrédients comme arômes. Garder OFF + CAA/MEXT comme bibliothèque de preuves pour M5 RAG ; prioriser les séries de recherche réelles pour M1/M2/M3/M4. Décision : étendre Google Trends à 150 sujets, conserver intégralement les 30 historiques et développer un CNN 1D en M3 sous protocole comparatif.
3. **Lot 1 de +60** : génération du catalogue, vérification des collisions d'identifiants et plan de 300 séries théoriques (60 × 5). `pytrends` non officiel testé sur 5 puis 25 requêtes ; arrêt après réponse `429 Too Many Requests`. Bilan intermédiaire : 5 nouveaux concepts représentés, 23 séries et 2 162 observations ; assemblage non publiable sans QA.
4. **Lot 2 de +60** : catalogue total à 150 sujets distincts, dont 115 encore sans historique au moment du plan. Plan de **23 comparaisons de cinq termes par pays**, 115 exports potentiels sur cinq marchés. Liens et correspondances créés dans `catalogues/`.
5. **Collecte manuelle assistée** : pour US, FR, JP, KR, AE, ouverture des liens Google Trends Explore et téléchargement de la courbe « Évolution de l'intérêt dans le temps » au format `multiTimeline.csv`. Le script local `sillage_gt_auto_import_downloads.py --market XX --watch` **n'interroge pas Internet** : il surveille Téléchargements, reconnaît les cinq colonnes d'un lot, copie sous `GT_BATCH__<MARCHE>__<NNN>.csv` et conserve l'original. Les exports sont préparés séquentiellement pour éviter l'attribution erronée d'un marché. L'importeur vérifie champs, dates, valeurs et provenance ; `<1` rejeté pour revue, pas transformé en valeur arbitraire.
6. **Assemblage final `ASSEMBLAGE_20261201T112908Z`** : 150/150 concepts représentés, **66 889 observations** (12 784 historiques intactes + 54 105 nouvelles), 588 nouvelles séries, 1 637 cellules rejetées, 556 nouvelles séries complètes sur 94 mois. Source : `07_BILAN_QA.json`, 23 fichiers single et 114 batch traités. 150 présents ≠ 150 × 5 séries admissibles.
7. **Filtrage technique final `GT150_TECH_20261201T115640Z`** : commande `sillage_gt150_finaliser.py` exécutée sur PC ; sortie console confirmée : 724 séries au total, **636 séries admissibles aux tests CNN**, 88 en revue ; 66 889 observations conservées, **59 784 admissibles**, 7 105 en revue ; 147/150 concepts ont au moins une série techniquement admissible ; SQLite `integrity_check=ok`. Le fichier complet `07_TECHNICAL_QA_REPORT.json` de cette étape n'a pas été fourni dans cet échange ; ces chiffres sont enregistrés comme *résultat de console transmis*, pas comme relecture indépendante du fichier.
8. **Décision finale** : gel des données de collecte ; préparation des jeux M1/M3/M4. M2 conserve ses labels expérimentaux existants : pas de faux réentraînement supervisé à 150 labels. Le CNN M3 n'est **pas encore entraîné** à ce stade.

## Résultats confirmés vs état à venir

| Phase | Statut | Suite nécessaire |
|---|---|---|
| Collecte OFF/Japon et scan global | Exécuté, QA technique `ok` | Validation métier des candidats, pas de nouveau scan |
| Collecte Google Trends 30→150 | Exécutée | Contrôle des séries retenues et périmètres d'export |
| Base GT150 SQLite dérivée | Exécutée sur PC ; `integrity_check=ok` | Vérifier le QA final complet et contrats des modèles |
| 150 labels pour M2 | **Non réalisés** | Revue des labels si un réentraînement M2 est envisagé |
| CNN M3 | **Non entraîné par cette livraison** | Expérience Last Value → fenêtres → CNN, comparaison honnête |
| M5 RAG sur OFF/Japon | Base de preuves disponible | Indexation/requêtes filtrées, citations et contrôle d'hallucinations |
| GitHub | Pack de documentation fourni | Publication depuis Git Bash sous identité GitHub ROUA27 |

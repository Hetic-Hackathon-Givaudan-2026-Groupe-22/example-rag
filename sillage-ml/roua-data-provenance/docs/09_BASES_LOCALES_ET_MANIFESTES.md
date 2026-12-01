# Bases existantes sur le poste — références, pas blobs GitHub

**Sous-répertoire projet :** `C:\Users\chadh\Projects\Givaudan`. Ces chemins ont été observés dans les bilans et consoles ; ils peuvent changer si les dossiers sont déplacés. Les noms de répertoires sont conservés ici sans divulguer publiquement le chemin d'utilisateur Windows complet.

| Base ou jeu | Chemin relatif dans `Givaudan/` | Statut au 01/12/2026 |
|---|---|---|
| Source OFF brute | `SILLAGE_OFF_BULK_V2/bulk_off_input/en.openfoodfacts.org.products.csv.gz` | Original conservé ; SHA256 dans QA global V3 |
| Master historique V1 | `SILLAGE_DATA_MASTER_V1/04_master/build_20261130T191401249335Z_555bef5d/sillage_data_master.sqlite` | Base antérieure, n'a pas été écrasée |
| Japon V2 (copie de référence) | `SILLAGE_GLOBAL_V3_SUPPORT/japan_flavors_v2_reference.sqlite` | 11 680 CAA / 2 538 MEXT + couches saveurs candidates |
| **Global OFF + Japon + Google V3** | `SILLAGE_DATA_MASTER_V1/04_master/global_v3/FULL_20261130T203902205727Z_bdf285/sillage_global_evidence_v3.sqlite` | **FULL terminé**, intégrité `ok`, lexiques à valider |
| Bilan V3 | `SILLAGE_DATA_MASTER_V1/04_master/global_v3/FULL_20261130T203902205727Z_bdf285/BILAN_QA_GLOBAL_V3.json` | Fichier de QA réel |
| Assemblage Google Trends 150 | `SILLAGE_GT_150_RUNS/ASSEMBLAGE_20261201T112908Z/` | 66 889 observations, 150 sujets, brut dérivé non altéré |
| **Base Google Trends filtrée** | `SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z/sillage_gt150_tech_curated.sqlite` | Intégrité `ok`, 636 séries techniquement admissibles selon console |
| Jeux M1 / M3 / M4 | `SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z/csv/` | M1 long, M3/M4 94 mois, audits, observations en revue |
| QA technique final GT150 | `SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z/07_TECHNICAL_QA_REPORT.json` | **Non transmis dans cette conversation** ; à relire avant validation scientifique |

## Pourquoi les bases binaires ne sont pas dans le commit ?

1. La V3 OFF peut dépasser la limite GitHub de **100 Mo par fichier** ; pousser 4,94 millions de records dans `git` n'est ni adapté ni conseillé.
2. OFF est sous ODbL et d'autres sources ont leurs conditions. Aucun droit de redistribution totale ou de fusion propriétaire n'a été établi pour cette publication.
3. Les exports Google Trends sont soumis à des règles de réutilisation distinctes ; l'autorisation de télécharger un CSV pour analyser localement ne confirme pas le droit de le rendre public sous forme de dataset.
4. **Le code, les schémas, les catalogues, les QA agrégés et les empreintes** sont fournis pour audit ; les bases réelles restent sur le PC et pourront être livrées en stockage privé conforme aux droits après revue.

Pour fournir les fichiers binaires à Tech, privilégier un canal privé autorisé, accompagnés d'un manifeste de taille/empreinte, sans passer par le dépôt GitHub public. Ne pas utiliser Git LFS comme prétexte pour ignorer les licences.

## Manifeste reproductible

`MANIFEST_SCRIPTS_SHA256.json` conserve les empreintes SHA-256 des scripts exacts présents dans ce commit. Les QA de leurs données ont été désidentifiés en retirant les chemins locaux absolus ; aucun résultat historique n'a été réécrit.

## Inventaire privé exécutable (script externe au commit)

Le pack de publication contient aussi `preparer_manifest_bases_privees.py` : il inspecte les chemins réels des bases sur le PC et crée un manifeste **local privé** avec taille et hachage lorsque raisonnable. Aucune lecture réseau, aucun `git push`, aucune copie des données. Le pack conserve ce script en dehors du sous-dossier Git afin que le manifeste privé ne soit pas accidentellement ajouté au commit.

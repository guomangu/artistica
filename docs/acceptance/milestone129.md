# J129 — import local d’une étape distante dans l’archive

## Grille d’acceptance statique

| Critère | État | Éléments à examiner après intégration |
| --- | --- | --- |
| La commande cible un plan et un `stage_id`; elle valide localement la structure, les références du plan et l’étape, sans vérifier la fraîcheur du devis ni appeler un fournisseur. | À vérifier statiquement | Service, dispatch CLI et frontière avec `preflight_plan`. |
| L’inventaire JSON local strict est versionné, lie `plan_id` et `stage_id`, et référence exactement une fois chaque `output_artifact_id` et chaque checkpoint de l’étape; les références manquantes, supplémentaires ou dupliquées sont refusées. | À vérifier statiquement | Schéma d’inventaire et validation sémantique de son contenu. |
| Les chemins source sont relatifs et sans traversée; les cibles d’artefacts et de checkpoints viennent du plan sous `stage.archive_directory` (`workspace/media/NN_<stage>`). Une collision artefact/checkpoint n’est permise que si destination et source relative sont identiques, avec références fusionnées. | À vérifier statiquement | Résolution des chemins et comparaison des références source/cible. |
| `checkpoint.source_path` peut désigner un fichier régulier ou un répertoire. Un fichier est publié sous le nom plan-déterminé `checkpoint-<sha256(checkpoint_id)>.bin`; un répertoire est copié récursivement en ne prenant que les fichiers réguliers, sans suivre de lien ni accepter de fichier spécial. | À vérifier statiquement | Classification de la source, règle de destination, parcours récursif sans symlink. |
| `--max-total-bytes` est explicite et strictement positif; octets totaux et nombre d’entrées sont précomptés et bornés avant toute copie. Taille et SHA-256 sont calculés sur la lecture locale puis revérifiés pendant la copie. | À vérifier statiquement | Parsing des limites, inventaire de l’arborescence et boucle de copie/hash. |
| Chaque fichier est publié atomiquement sans écrasement. Une cible existante n’est acceptée que si ses octets, sa taille et son hash correspondent; sinon l’opération est bloquée. Un nouvel essai identique est idempotent. | À vérifier statiquement | Primitive de publication, comparaison des destinations existantes et branches de conflit/reprise. |
| Le manifeste partagé `workspace/media/<archive.manifest_file>` contient une entrée de stage avec plan, étape, artefacts/checkpoints, destinations, tailles et SHA-256; un stage identique est idempotent. Aucun manifeste étranger n’est remplacé; la mise à jour atomique n’est permise que pour un manifeste valide du même plan, après vérification de toutes les copies. | À vérifier statiquement | Lecture/validation du manifeste existant, fusion du stage et publication atomique no-clobber. |
| En cas d’échec partiel, le nettoyage se limite aux temporaires et aux inodes créés par l’appel; les fichiers déjà vérifiés sont conservés pour permettre une reprise. La source et le dépôt restent intacts. | À vérifier statiquement | Chemin de rollback et vérifications d’identité d’inode. |
| Les chemins sont protégés contre les liens et changements de composants pendant l’opération; la sortie utilisateur ne divulgue pas de contenu brut, de prompts ni de détails filesystem/provider. | À vérifier statiquement | Ouvertures sécurisées de chaque composant et rapport/gestion d’erreurs CLI. |
| Les docs expliquent l’usage local, la base portable `<workspace-root>`, la destination `workspace/media/NN_<stage>` et l’équivalent `../media` depuis le checkout, ainsi que no-clobber, reprise et limites. | À vérifier statiquement | Guide workflow, guide opérateur et documentation d’architecture/readiness. |

## Validation

- Cette grille décrit des critères à confirmer par lecture du diff intégré; elle ne constitue pas une preuve d’exécution.
- Tests, build, import/runtime OWOW, exécution de la commande et validation comportementale : **`DEFERRED_USER`**; aucun n’est lancé pour J129.
- Readiness globale : **NON ÉVALUÉE**; le gate reste fermé.
- Aucun accès Vast/SSH/GPU, modèle, vidéo/audio ou fichier média du workspace n’est effectué dans cette phase.

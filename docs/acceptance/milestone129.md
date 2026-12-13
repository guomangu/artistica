# J129 — import local d’une étape distante dans l’archive

## Grille d’acceptance statique

| Critère | État | Éléments à examiner après intégration |
| --- | --- | --- |
| La commande cible un plan et un `stage_id`; elle valide localement la structure, les références du plan et l’étape, sans vérifier la fraîcheur du devis ni appeler un fournisseur. | À vérifier statiquement | Service, dispatch CLI et frontière avec `preflight_plan`. |
| L’inventaire JSON local strict est versionné, lie `plan_id` et `stage_id`, et référence exactement une fois chaque `output_artifact_id` et chaque checkpoint de l’étape; les références manquantes, supplémentaires ou dupliquées sont refusées. | À vérifier statiquement | Schéma d’inventaire et validation sémantique de son contenu. |
| Les chemins source sont relatifs, sans composant de traversée; les cibles proviennent du plan et restent sous `stage.archive_directory` (chemin canonique `workspace/media/NN_<stage>`). Les collisions source/cible, répertoires, fichiers spéciaux et liens symboliques sont refusés. | À vérifier statiquement | Résolution des chemins et descripteurs de répertoire source/destination. |
| `--max-total-bytes` est explicite et strictement positif; les tailles totales sont bornées avant toute copie. La taille et le SHA-256 sont calculés sur la lecture locale et revérifiés pendant la copie. | À vérifier statiquement | Parsing de l’option, précontrôle de taille et boucle de copie/hash. |
| Chaque fichier est publié atomiquement sans écrasement. Une cible existante n’est acceptée que si ses octets, sa taille et son hash correspondent; sinon l’opération est bloquée. Un nouvel essai identique est idempotent. | À vérifier statiquement | Primitive de publication, comparaison des destinations existantes et branches de conflit/reprise. |
| Le manifeste d’étape contient les identifiants du plan, de l’étape, des artefacts et checkpoints, les destinations, tailles et SHA-256; il n’est publié sans écrasement qu’après vérification de toutes les sorties. | À vérifier statiquement | Préparation et publication du manifeste final. |
| En cas d’échec partiel, le nettoyage se limite aux temporaires et aux inodes créés par l’appel; les fichiers déjà vérifiés sont conservés pour permettre une reprise. La source et le dépôt restent intacts. | À vérifier statiquement | Chemin de rollback et vérifications d’identité d’inode. |
| Les chemins sont protégés contre les liens et changements de composants pendant l’opération; la sortie utilisateur ne divulgue pas de contenu brut, de prompts ni de détails filesystem/provider. | À vérifier statiquement | Ouvertures sécurisées de chaque composant et rapport/gestion d’erreurs CLI. |
| Les docs expliquent l’usage local, la base portable `<workspace-root>`, la destination `workspace/media/NN_<stage>` et l’équivalent `../media` depuis le checkout, ainsi que no-clobber, reprise et limites. | À vérifier statiquement | Guide workflow, guide opérateur et documentation d’architecture/readiness. |

## Validation

- Cette grille décrit des critères à confirmer par lecture du diff intégré; elle ne constitue pas une preuve d’exécution.
- Tests, build, import/runtime OWOW, exécution de la commande et validation comportementale : **`DEFERRED_USER`**; aucun n’est lancé pour J129.
- Readiness globale : **NON ÉVALUÉE**; le gate reste fermé.
- Aucun accès Vast/SSH/GPU, modèle, vidéo/audio ou fichier média du workspace n’est effectué dans cette phase.

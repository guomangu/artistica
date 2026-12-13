# J129 — import local d’une étape distante dans l’archive

## Grille d’acceptance statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| `remote-plan archive-stage` valide structure, références et stage sans appeler `preflight_plan` ni consulter un fournisseur; utilisable après expiration du devis. | ☑ Revue statique | `archive.py::archive_remote_stage`, `service.py::archive_remote_stage`, dispatch et parser CLI. |
| Le projet indiqué doit être exactement `<workspace-root>/workspace/<projet>`; les descripteurs no-follow et identités sont vérifiés avant création. | ☑ Revue statique | `archive.py::_validate_project_location`; aucun `ProjectStore` n’est initialisé. |
| L’inventaire strict référence exactement une fois tous les `output_artifact_ids` et checkpoints du stage; destinations toujours dérivées du plan. | ☑ Revue statique | `remote-media-stage-import.schema.json`, `archive.py::_build_files` et `_validate_plan_selection`. |
| Sources relatives, absence de symlinks/spéciaux/traversées, séparation source-cible et détection de collision entrées plan/inventaire, sorties et manifeste. | ☑ Revue statique | Résolution dirfd/O_NOFOLLOW, snapshots d’inodes et contrôles de chemins dans `archive.py`. |
| Checkpoint fichier vers nom déterministe; checkpoint dossier copié récursivement en fichiers réguliers, sans suivre les liens. Dossier vide ou sous-dossier vide refusé. | ☑ Revue statique | `_checkpoint_file_name`, `_walk_checkpoint_directory`, précomptage des entrées. |
| Le plafond positif `--max-total-bytes` et le plafond d’entrées sont vérifiés avant copie; tailles et SHA-256 sont calculés puis vérifiés pendant la copie. | ☑ Revue statique | Parsing CLI, `archive.py::_build_files`, `_hash_source`, `_copy_file_no_clobber`. |
| Publication par fichier atomique sans écrasement; existant accepté uniquement si taille/hash correspondent; copie partielle relançable et idempotente. | ☑ Revue statique | `archive.py::_copy_file_no_clobber`, nettoyage borné aux temporaires/inodes créés. |
| L’entrée d’archive matérialise les 22 champs `archive.manifest_fields` : `plan_id`, `schema_version`, `artifact_ids`, `stage_id`, `relative_paths`, `sizes`, `sha256`, `media_types`, `formats`, `parameters`, `prompts`, `component_versions`, `licenses`, `logs`, `checkpoints`, `created_at`, `offer_id`, `quote_id`, `quoted_at`, `valid_until`, `revalidated_at`, `copy_verification`. | ☑ Revue statique | `_MANIFEST_FIELDS`, `_stage_record`, `_validate_manifest_and_files`; validation de la couverture, des fichiers et des métadonnées. |
| Les logs sont listés seulement si un artefact de sortie déclaré a `kind` exactement `log` ou `log_file`; les autres doivent être déclarés comme artefacts ou checkpoint. `created_at` est l’heure d’écriture de l’entrée d’archive. | ☑ Revue statique | `_stage_record`; documenté dans workflow, opérateur, architecture et readiness. |
| Le manifeste global est protégé par `workspace/media/.owow-archive.lock`, verrou caché et privé, conservé par l’importateur. Un manifeste externe/invalide n’est pas écrasé; seul un manifeste valide du même plan peut être mis à jour. | ☑ Revue statique | `_acquire_manifest_lock`, `_publish_manifest`; mise à jour atomique et état `indeterminate` en cas de publication non confirmée. |
| Une revalidation du seul devis garde le même plan/fingerprint; fingerprint exclut `provider_offer`/`cost_plan`, mais couvre le stage (dont `execution.provider_id`) et ses artefacts/composants référencés. Toute modification de ces données demande nouveau `plan_id`, manifeste distinct et chemins versionnés, sans écraser les résultats antérieurs. | ☑ Revue statique | `_stage_fingerprint`, règle d’idempotence de `_publish_manifest`; documentation J129. |
| La commande n’imprime aucun prompt ni détail de chemin/provider; `indeterminate` retourne le code CLI `2` sans digest confirmé. | ☑ Revue statique | Allowlist de sortie CLI, `_safe_error`, `main()` et documentation de reprise. |

## Validation

- Cette grille atteste une revue du code et des documents uniquement; elle ne prouve pas l’exécution ni le comportement contre des courses filesystem.
- `git diff --check` et parsing JSON des schémas sont les seules validations exécutées.
- Aucun test, build, import/runtime OWOW, exécution de commande, accès Vast/SSH/GPU, modèle ou média n’a été effectué; validation comportementale : **`DEFERRED_USER`**.
- Readiness globale : **NON ÉVALUÉE**; le gate reste fermé.

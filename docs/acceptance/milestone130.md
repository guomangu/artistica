# J130 — schéma du manifeste d’archive distant

## Grille d’acceptance statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| Le schéma est JSON Schema Draft 2020-12, version du manifeste `1.0.0`, fermé sur l’objet racine; `plan_schema_version` reste distinct et accepte `1.1.0`, `1.2.0`, `1.3.0`. | ☑ Revue statique | `remote-media-archive-manifest.schema.json`, comparé à `archive.py::_MANIFEST_VERSION` et `_manifest_base`. |
| Objet racine du manifeste : `schema_version`, `plan_id`, `plan_schema_version`, `manifest_file`, `stages`; les étapes sont des entrées versionnées, ordonnées par le plan. | ☑ Revue statique | `_manifest_base`, `_validate_manifest_and_files`. Le plan contrôle l’appartenance, l’unicité des `stage_id` et l’ordre; le tableau initial peut être vide. |
| Chaque `stageRecord` fermé contient les 22 champs `archive.manifest_fields` : `plan_id`, `schema_version`, `artifact_ids`, `stage_id`, `relative_paths`, `sizes`, `sha256`, `media_types`, `formats`, `parameters`, `prompts`, `component_versions`, `licenses`, `logs`, `checkpoints`, `created_at`, `offer_id`, `quote_id`, `quoted_at`, `valid_until`, `revalidated_at`, `copy_verification`. Le `stageRecord` ajoute `archive_directory`, les empreintes plan/stage, `artifacts` et `files`. | ☑ Revue statique | `_MANIFEST_FIELDS`, `_stage_record`, validation des clés exactes dans `_validate_manifest_and_files`. |
| Les formes imbriquées fermées correspondent au writer : `fileRecord` (cible, IDs artefact/checkpoint, taille, hash, copie vérifiée), artefact sortie, checkpoint, log déclaré, version/licence de composant et prompt. `parameters` reste un objet JSON à contenu ouvert. | ☑ Revue statique | `_manifest_file_record`, `_stage_record`; définitions `$defs` du schéma; structure de `stages[].prompts` dans le schéma du plan. |
| Les types, motifs de digest, tailles non négatives, chemins relatifs grossièrement sûrs, horodatage d’archive UTC et limites par tableau reflètent les contrôles déclarés. Le schema n’est pas à lui seul une autorisation d’écrire un chemin. | ☑ Revue statique | Helpers `_id_string`, `_safe_relative_parts`, `_is_utc_timestamp`; note : la validation runtime ajoute composants UTF-8 ≤255 octets, confinement, traversée, contrôles et course filesystem. |
| Les plafonds `maxItems` du schéma sont par tableau. Le runtime borne aussi à 10 000 le nombre total de `files` à travers toutes les étapes; cette borne globale n’est pas exprimable par ces tableaux séparés. | ☑ Revue statique | `_MAX_ENTRIES` et compteur `total_entries` de `_validate_manifest_and_files`; descriptions du schéma. |
| Les invariants inter-champs restent contrôlés par `archive.py` : `files == copy_verification`, projections `relative_paths`/`sizes`/`sha256`, égalité des IDs/version au plan, coverage exacte des sorties/checkpoints, liens artefact ↔ fichier/taille/hash, confinement sous archive, ordre, fingerprints et vérification des octets présents. | ☑ Revue statique | `_validate_manifest_and_files`, `_stage_fingerprint`, `_verify_archived_files`; JSON Schema ne calcule pas le plan/fingerprint ni l’état filesystem. |
| Le snapshot de devis peut rester celui de l’archive précédente après revalidation seule. L’empreinte est calculée selon le stage et les artefacts/composants référencés; la forme JSON seule ne recalcule pas cette empreinte. | ☑ Revue statique | `_stage_fingerprint`, `_publish_manifest`; `provider_offer`/`cost_plan` sont exclus, mais le stage (dont `execution.provider_id`) est couvert. |
| Le manifeste est explicitement décrit comme local, non signé et sans preuve d’authenticité/provenance; `copy_verified` et les hash déclarés n’attestent pas l’auteur ni la vérité de l’origine. | ☑ Revue statique | Description de l’objet racine du manifeste, guides et readiness. |
| Guides et readiness distinguent validation de forme JSON Schema et vérifications sémantiques/filesystem runtime; aucun benchmark code ou dépendance in-toto/SLSA n’est repris. | ☑ Revue statique | Workflow média, guide opérateur, audit stockage, framework-readiness. |

## Validation

- Cette grille consigne une revue source/schema/docs seulement; elle ne prouve aucun comportement à l’exécution ni l’authenticité des données archivées.
- Parsing JSON et `git diff --check` sont autorisés; aucun test automatisé, build, import/runtime OWOW ou commande n’est exécuté pour J130.
- Aucun accès média, fournisseur/Vast, API, SSH, GPU ou téléchargement de modèle n’est effectué.
- Readiness globale : **NON ÉVALUÉE**; gate fermé; validation comportementale : **`DEFERRED_USER`**.

# J133 — documenter le validateur JSON Schema local optionnel

## Grille d’acceptation statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| Le noyau ne déclare aucune dépendance obligatoire; l’extra optionnel `remote-preflight` fournit `jsonschema` et `rfc3986-validator`. | ☑ Revue statique | `pyproject.toml` (`project.dependencies`, `project.optional-dependencies`). |
| Un appel explicite à `owow.remote_media.schema_validation.validate_local_schema_instance(...)` valide la structure d’une instance par rapport à un schéma local allowlisté; l’absence de l’extra ou un validateur indisponible lève `SchemaValidationUnavailable`. | ☑ Revue statique | `src/owow/remote_media/schema_validation.py` (`_PACKAGED_SCHEMAS`, `validate_local_schema_instance`, `SchemaValidationUnavailable`). |
| Pendant `remote-plan archive-stage`, le validateur JSON Schema est déjà appelé pour valider le plan et l’inventaire; il n’est pas appelé pour valider le manifeste de sortie. | ☑ Revue statique | `src/owow/remote_media/archive.py` (`_validate_plan_schema`, `_validate_inventory_schema`); absence de validation de manifeste dans le chemin d’archivage. |
| J133 n’ajoute ni sous-commande CLI dédiée à la validation du manifeste ni appel automatique qui valide ce manifeste dans `archive-stage`. | ☑ Revue statique | Diff J133 limité à la documentation; le parseur CLI et le chemin d’archivage ne changent pas. |
| L’extra peut donc être requis par les validations des entrées plan/inventaire de `archive-stage`, et par tout appel explicite au validateur; l’extra demeure optionnel pour le noyau. | ☑ Revue statique | Dépendances `pyproject.toml`, call sites dans `archive.py` et `schema_validation.py`. |
| Les contraintes sémantiques et filesystem propres au manifeste restent dans `archive.py`; une validation structurelle seule ne les remplace pas et ne prouve pas l’authenticité. | ☑ Revue statique | `src/owow/remote_media/archive.py`, schéma du manifeste, documentation du workflow. |
| La documentation ne prétend pas qu’OWOW n’a aucune dépendance `jsonschema`; elle précise qu’aucun code de `jsonschema` n’est repris. Les grilles J129–J132 restent inchangées. | ☑ Revue statique | `docs/usage/operator.md`, `docs/usage/remote-media-workflow.md`; périmètre du diff J133. |

## Limites de validation

- Cette grille consigne une revue de documentation et de code source uniquement.
- Aucun comportement runtime n’est validé : l’API, le validateur, la commande `archive-stage` et OWOW ne sont pas exécutés.
- Aucun test automatisé, build, import/runtime OWOW, plugin, média, API/provider, accès Vast/SSH, GPU ou téléchargement de modèle n’est exécuté pour J133.
- Readiness globale : **NON ÉVALUÉE**; gate fermé; validation comportementale : **`DEFERRED_USER`**.

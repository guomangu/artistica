# J132 — allowlist du schéma de manifeste d’archive

## Grille d’acceptation statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| `remote-media-archive-manifest.schema.json` est inclus dans `_PACKAGED_SCHEMAS`, le mécanisme d’allowlist de `schema_validation.py`. | ☑ Revue statique | `src/owow/remote_media/schema_validation.py` (`_PACKAGED_SCHEMAS`). |
| Le schéma versionné existe déjà sous `src/owow/schemas/`; les règles `package-data` existantes couvrent `schemas/*.schema.json`. Aucune évolution de schéma, version, base de données ou migration n’est nécessaire. | ☑ Audit statique | `src/owow/schemas/remote-media-archive-manifest.schema.json`, `pyproject.toml` (`tool.setuptools.package-data`); avis DB J132. |
| L’ajout à l’allowlist permet une validation structurelle explicite du manifeste local; il ne branche pas JSON Schema dans la commande `remote-plan archive-stage`. | ☑ Revue statique | Diff J132 de `schema_validation.py`; appels de validation de plan et d’inventaire dans `archive.py`. |
| Les invariants sémantiques et filesystem restent du ressort de `archive.py` : couverture et références plan/stage, correspondance des entrées, chemins, tailles, SHA-256 et copie vérifiée. Le schéma ne remplace pas ces contrôles. | ☑ Revue statique | `src/owow/remote_media/archive.py`, description du schéma et docs architecture/workflow. |
| Les liens SLSA de l’audit d’architecture et du runbook média pointent vers Build Provenance v1.2; les références v1.1 aux schémas de plans média restent inchangées. | ☑ Revue statique | `docs/architecture/storage_security_audit.md`, `docs/usage/remote-media-workflow.md`. |
| Les documents distinguent validation de structure, invariants d’import et absence de preuve d’authenticité. | ☑ Revue statique | Audit de sécurité et runbook média distant. |
| Aucune dépendance, règle de migration ou modification de schéma de plan n’est ajoutée par J132. | ☑ Revue statique | Diff intégré limité à l’allowlist et aux documents; audit DB/package. |

## Limites de validation

- Cette grille consigne seulement une revue statique des fichiers et des changements.
- Aucun comportement runtime n’est validé : la commande, le validateur et OWOW ne sont pas exécutés.
- Aucun test automatisé, build, import/runtime OWOW, plugin, média, API/provider, accès Vast/SSH, GPU ou téléchargement de modèle n’est exécuté pour J132.
- Readiness globale : **NON ÉVALUÉE**; gate fermé; validation comportementale : **`DEFERRED_USER`**.

# J134 — actualiser la grille de maturité

## Grille d’acceptation statique

| Critère | État statique | Preuve relue |
| --- | --- | --- |
| L’introduction ne présente plus J103 comme dernière mise à jour et précise que les jalons documentaires ne constituent pas une preuve de maturité ni un passage du gate. | ☑ Revue statique | `docs/acceptance/framework-readiness.md`; `CAHIER_DES_CHARGES.md` reste autoritaire. |
| J131 est résumé comme repère documentaire de culture et de benchmarks conceptuels, sans capacité livrée présumée. | ☑ Revue statique | `CULTURE.md`, `BENCHMARKS.md`, grille de readiness. |
| J132 est résumé comme ajout du schéma de manifeste à l’allowlist pour validation structurelle explicite; `archive-stage` ne valide pas le manifeste de sortie avec ce schéma. | ☑ Revue statique | `schema_validation.py`, `archive.py`, grille de readiness. |
| J133 distingue l’extra optionnel `remote-preflight` du noyau sans dépendance obligatoire et documente `SchemaValidationUnavailable` quand `jsonschema` n’est pas importable. | ☑ Revue statique | `pyproject.toml`, `schema_validation.py`, guides opérateur et distant. |
| `archive-stage` utilise JSON Schema pour le plan et l’inventaire d’entrée, mais pas pour le manifeste de sortie; les invariants sémantiques et filesystem du manifeste restent dans `archive.py`. | ☑ Revue statique | `_validate_plan_schema`, `_validate_inventory_schema` et chemin `archive_remote_stage`. |
| Les preuves des lignes opérateur et installation renvoient aux commandes/guides et aux dépendances obligatoires ou optionnelles; elles ne certifient pas le fonctionnement complet. | ☑ Revue statique | Tableau des sept conditions et références `docs/usage/operator.md`, `docs/usage/installation.md`, `pyproject.toml`. |
| Aucune condition de maturité ni case du gate n’est cochée; les sept états restent `Non évalué` et la validation comportementale reste `DEFERRED_USER`. | ☑ Revue statique | Les sept lignes du tableau et la section « Gate objectif de transition ». |

## Limites de validation

- Cette grille consigne une revue de texte et de références uniquement; les mises à jour J131–J133 ne sont pas une preuve de maturité.
- Aucun comportement runtime n’est validé : le validateur, `archive-stage`, OWOW et les fonctionnalités du framework ne sont pas exécutés.
- Aucun test automatisé, build, import/runtime OWOW, plugin, média, API/provider, accès Vast/SSH, GPU ou téléchargement de modèle n’est exécuté pour J134.
- Readiness globale : **NON ÉVALUÉE**; gate fermé; validation comportementale : **`DEFERRED_USER`**.

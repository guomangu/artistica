# Grille d’acceptation statique — types d’objets `TransformContract` J120

Revue statique seulement; aucun comportement n’est exécuté ni attesté.

| Critère | Constat à vérifier | Statut |
| --- | --- | --- |
| Construction directe | `plugin`, `reversibility`, `execution`, `requirements` et `cost_profile` doivent être des instances des classes attendues (sous-classes admises); une valeur d’une autre classe, un mapping ou `None` déclenche `ValueError`. | [x] Revue du code intégré |
| `from_dict` | Les cinq parsers existants (`PluginRef.from_dict`, `Reversibility.from_dict`, `ExecutionProfile.from_dict`, `Requirements.from_dict`, `CostProfile.from_dict`) restent utilisés; aucune conversion automatique n’est ajoutée au constructeur direct. | [x] Revue du code intégré |
| Valeurs par défaut | Les `default_factory=Requirements` et `default_factory=CostProfile` restent inchangés. | [x] Revue du code intégré |
| Portée | `inputs`, `outputs`, `capabilities` et `extensions` restent hors scope; aucun changement de schéma, DB/migration ou dépendance. | [x] Revue statique du diff intégré |

## État

- [x] Revue statique intégrée du modèle et de la documentation terminée; aucun comportement n’est attesté.
- [x] Readiness **NON ÉVALUÉE**; gate fermé.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.
- [x] `git diff --check` après intégration au dépôt principal passe.

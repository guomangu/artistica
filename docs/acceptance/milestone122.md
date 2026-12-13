# Grille d’acceptation statique — `Artifact.owner` et `overwrite_policy` J122

Revue statique seulement; aucun comportement n’est exécuté ni attesté.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| Schéma | `owner` est `human` / `framework` / `plugin` / `external`; `overwrite_policy` est `never` / `new_artifact` / `new_version`. Pour `owner=human`, `locked` vaut `true` et la politique vaut `never`. | [x] Audit statique du schéma |
| Construction directe | `Artifact.__post_init__` et `from_dict` partagent les mêmes enums et la même règle croisée; toute valeur invalide provoque `ValueError`, sans coercition ni normalisation. | [x] Revue du code intégré |
| Parsing | Les contrôles de `owner` et `overwrite_policy` passent par le validateur partagé; les autres contrôles existants de `locked` restent en place. | [x] Revue du code intégré |
| Store | `src/owow/storage/store.py` n’est pas modifié; ses garde-fous et sa normalisation existants restent inchangés. | [x] Revue du diff intégré |
| Portée | Aucun schéma, stockage/DB, migration ou dépendance modifié. | [x] Revue statique du diff intégré |
| Documentation | Le guide d’architecture, le guide plugin et la readiness décrivent ces contraintes. | [x] Revue des documents intégrés |

## État

- [x] Revue statique intégrée du modèle et des documents terminée; aucun comportement n’est attesté.
- [x] `git diff --check 04f129c..HEAD` après intégration principale : propre.
- [x] Readiness **NON ÉVALUÉE**; gate fermé.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.

# Grille d’acceptation statique — `Artifact.provenance` J125

Cette grille décrit le contrat attendu et le périmètre de la revue. Elle ne
constitue pas une validation comportementale.

| Critère | Contrat à vérifier après intégration | Statut |
| --- | --- | --- |
| Type de `provenance` | `Artifact.__post_init__` exige `isinstance(provenance, Provenance)`; les sous-classes sont admises. Un mapping, `None` ou toute autre valeur provoque un `ValueError` tôt, sans coercition. | [x] Revue du code intégré |
| Parsing explicite | `Artifact.from_dict` continue d’appeler `Provenance.from_dict`; aucune conversion implicite n’est ajoutée au constructeur direct. | [x] Revue du code intégré |
| Sérialisation | `Artifact.to_dict` conserve son comportement actuel. | [x] Revue du code intégré |
| Portée inchangée | Schéma JSON, stockage, DB, migrations et dépendances ne sont pas modifiés par J125. | [x] Revue statique du diff intégré |
| Documentation | Architecture, guide plugin et readiness décrivent la vérification de type sans prétendre une validation comportementale. | [x] Revue des documents intégrés |

## État

- [x] Revue statique intégrée du code et des documents terminée; aucun comportement n’est attesté.
- [x] `git diff --check 62c3e03..HEAD` après intégration principale : propre.
- [x] Readiness **NON ÉVALUÉE**; gate fermé.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.

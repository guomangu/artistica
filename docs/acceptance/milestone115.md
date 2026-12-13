# Grille d’acceptation statique — `Requirements.network` et `gpu` J115

Revue statique du schéma, du modèle, du registre et de la documentation. Aucun
comportement n’a été exécuté.

| Critère | Constat attendu | Statut |
| --- | --- | --- |
| Schéma | `network` et `gpu` sont facultatifs, enum `not_required` / `optional` / `required`, défaut `not_required`; `null` est invalide. | [x] |
| Modèle | Construction directe et `from_dict` partagent la validation exacte de l’enum; omission/défaut donne `not_required`; type incorrect, `null` ou valeur inconnue sont rejetés. | [x] Revue du code intégré |
| Registre | Le registre utilise le même validateur pour les deux champs. | [x] Revue du code intégré |
| Documentation | Le guide et la readiness décrivent les mêmes règles et le périmètre ciblé. | [x] Revue des documents intégrés |
| Portée | Sémantiques planner/runtime de J107 préservées; aucun changement schema, DB/migration ou dépendance. | [x] Audit du schéma/DB en lecture seule |

## État

- [x] Revue statique intégrée du modèle, du registre et de la documentation; aucun comportement n’est attesté.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres écarts restent ouverts.
- [ ] **`DEFERRED_USER`** : validation comportementale des valeurs admises et
  refusées; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.
- [x] `git diff --check` après intégration au dépôt principal passe.

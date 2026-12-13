# Grille d’acceptation statique — `TransformContract.capabilities` J116

Périmètre : champ racine requis du contrat de transformation. Cette grille
consigne une revue statique seulement; aucun comportement n’est exécuté.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| Schéma | Tableau requis avec au moins un élément; chaque élément est une chaîne exacte de 1 à 160 caractères; valeurs uniques. | [x] Selon le schéma audité |
| Construction directe | Liste/tuple non vide; chaînes exactes, non vides et ≤160 caractères; doublons refusés; ordre préservé; valeur canonicalisée en tuple. | [x] Revue du code intégré |
| `from_dict` | Champ absent ou `null`, types incorrects, liste vide, éléments non textuels, chaîne vide/trop longue et doublons rejetés selon les mêmes règles que la construction directe. | [x] Revue du code intégré |
| `to_dict` | Sérialise `capabilities` en liste non vide, dans l’ordre conservé. | [x] Revue du code intégré |
| Champ distinct | `Requirements.capabilities` de J114 reste distinct et inchangé; aucune modification de schéma, DB/migration ou dépendance. | [x] Revue statique du diff intégré |
| Documentation | Le guide plugin et la readiness distinguent les capacités racines requises des capacités facultatives de `Requirements`. | [x] Revue statique des docs |

## État

- [x] Revue statique intégrée du modèle, du parseur, du sérialiseur et des docs; aucun comportement n’est attesté.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres écarts restent ouverts.
- [ ] **`DEFERRED_USER`** : validation comportementale des cas admis/refusés; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.
- [x] `git diff --check` après intégration au dépôt principal passe.

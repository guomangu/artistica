# Revue statique d’`ArtifactPort` — J110

La revue des règles ciblées du schéma, du constructeur direct, de
`from_dict`/`to_dict` et de la documentation est statique; elle ne valide pas
le comportement à l’exécution.

| Champ | Schéma | Constat statique code/doc |
| --- | --- | --- |
| `port_id` | Requis, chaîne de 1 à 120 caractères. | [x] Construction directe et parsing appliquent type exact et bornes; `to_dict` l’émet toujours. |
| `role` | Facultatif, chaîne de 0 à 200 caractères; `""` est valide. | [x] `None` direct/omission signifie absent; `null` du mapping rejeté. `to_dict` omet `None`, conserve `""`. |
| `kinds` | Requis, non vide; éléments chaînes de 1 à 160, uniques. | [x] Direct et parsing rejettent listes absentes/vides, mauvais types, tailles hors bornes et doublons; `to_dict` garde le tableau requis. |
| `media_types` | Facultatif; éléments chaînes de 1 à 200, uniques; tableau vide valide. | [x] Mapping omis devient vide; `null` rejeté. Direct et parsing appliquent type, bornes et unicité. `to_dict` omet le tableau vide. |
| `formats` | Facultatif; éléments chaînes de 1 à 80, uniques; tableau vide valide. | [x] Mapping omis devient vide; `null` rejeté. Direct et parsing appliquent type, bornes et unicité. `to_dict` omet le tableau vide. |
| Cardinalités / `optional` | `min_artifacts` entier ≥ 1, défaut 1; `max_artifacts` entier/null ≥ 1; `optional` booléen, défaut `false`. | [x] Contrôles existants conservés : `min_artifacts` omis vaut 1/null invalide; max omis ou null est `None`; `optional` omis vaut false/null invalide. `to_dict` émet min/optional et omet max quand `None`. |

Les listes directes sont canonisées en tuples. Les tableaux optionnels vides
`media_types` et `formats` sont omis à la sérialisation; leur sens vide est
conservé. `role: ""` reste présent. Les autres écarts imbriqués du schéma
restent ouverts et ne sont pas déclarés résolus par J110.

## État

- [x] Revue statique limitée aux règles ci-dessus; aucune preuve comportementale.
- [x] Le schéma `transform-contract.schema.json` a été parsé comme JSON; aucun
  validateur JSON Schema n’a été exécuté.
- [x] Readiness générale **NON ÉVALUÉE**; le gate reste fermé.
- [ ] **`DEFERRED_USER`** : vérifier les cas directs et `from_dict`/`to_dict` par
  exécution; aucun test n’a été lancé dans J110.
- [ ] **`DEFERRED_USER`** : aucune preuve de comportement runtime ou de plugin
  n’est fournie.
- [x] `git diff --check` après intégration.

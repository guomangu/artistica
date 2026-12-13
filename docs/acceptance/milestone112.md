# Grille d’acceptation statique — `output_policy` J112

Revue statique du diff backend, du guide et de readiness terminée. Les
constats ci-dessous décrivent le code et la documentation; aucun comportement
n’a été exécuté.

| Point | Critère à vérifier | Revue statique |
| --- | --- | --- |
| `output_policy` | Champ requis; chaîne exacte parmi `new_artifact` et `new_version`, sans valeur par défaut. | [x] Code · [x] Docs |
| Direct / `from_dict` | Les deux modes appliquent le même type exact et le même enum; omission et `null` explicite sont rejetés. | [x] Code · [x] Docs |
| Registre | Validation de `TransformRegistry` cohérente avec `ExecutionProfile` et le même enum. | [x] Code · [x] Docs |
| Défauts voisins | Aucun changement aux défauts existants (`cacheable=false`, `timeout_seconds=None`); `output_policy` ne devient pas facultatif. | [x] Code · [x] Docs |

## État et validations

- [x] Revue statique du diff backend, du guide et de readiness terminée; aucun
  comportement n’est attesté.
- [x] Diff backend limité à types/registre et documentation; aucun schéma
  JSON, stockage/DB ou dépendance n’a changé.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres lacunes restent
  ouvertes.
- [ ] **`DEFERRED_USER`** : toute validation comportementale directe, par
  mapping ou via registre reste différée; aucun runtime n’est exécuté ici.
- [x] Syntaxe JSON du seul schéma `transform-contract` parsée avec la
  bibliothèque standard; aucun validateur JSON Schema ou test exécuté.
- [x] `git diff --cached --check` passe pour cette grille.
- [x] `git diff --check` après intégration au dépôt principal passe.

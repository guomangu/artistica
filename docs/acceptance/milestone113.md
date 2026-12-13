# Grille d’acceptation statique — `CostProfile` texte J113

Revue statique backend et guide/readiness terminée. Les constats ci-dessous
décrivent le code et la documentation; aucun comportement n’a été exécuté.

| Champ | Règle à vérifier | Code | Docs |
| --- | --- | --- | --- |
| `currency` | Facultatif; chaîne exacte de trois lettres ASCII majuscules (`[A-Z]{3}`). `None` direct / omission de mapping signifie absent; `null` explicite est rejeté. | [x] | [x] |
| `estimate_basis` | Facultatif; chaîne exacte de 0 à 1 000 caractères; `""` valide. `None` direct / omission de mapping signifie absent; `null` explicite est rejeté. `to_dict` préserve `estimate_basis=""`. | [x] | [x] |

Les champs numériques `estimated_seconds`, `peak_memory_mb` et
`external_cost_minor_units` restent hors scope et inchangés.

## État et validations

- [x] Revue statique du diff code, du guide et de readiness terminée; aucun
  comportement n’est attesté.
- [x] Diff backend limité à ces champs textuels; règles numériques inchangées.
  Aucun schéma JSON, stockage/DB ou dépendance modifié.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres lacunes restent
  ouvertes.
- [ ] **`DEFERRED_USER`** : vérifier par exécution les formes admises/refusées,
  l’omission, `null`, les chaînes vides et la sérialisation.
- [x] Syntaxe JSON du seul schéma `transform-contract` parsée avec la
  bibliothèque standard; aucun validateur JSON Schema ou test exécuté.
- [x] `git diff --cached --check` passe pour cette grille.
- [x] `git diff --check` après intégration au dépôt principal passe.

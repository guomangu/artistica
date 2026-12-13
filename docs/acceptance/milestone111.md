# Grille d’acceptation statique — réversibilité J111

Revue statique du diff backend et du guide/readiness terminée. Les constats
ci-dessous sont des vérifications de code et de documentation; aucun
comportement n’a été exécuté.

| Champ | Règle à vérifier | Code | Docs |
| --- | --- | --- | --- |
| `reversible` | Booléen exact requis; `null` invalide. | [x] | [x] |
| `inverse_contract_id` | Chaîne exacte facultative de 1 à 200 caractères; `None` direct / omission absente, `null` de mapping invalide. | [x] | [x] |
| `loss_profile` | Chaîne exacte requise dans `none`, `known_loss`, `lossy`, `unknown`. | [x] | [x] |
| `losses` | Tableau facultatif de chaînes exactes de 1 à 300 caractères; doublons permis, tableau vide permis; omission donne vide, `null` de mapping invalide. Sérialisation d’un tableau vide par omission. | [x] | [x] |
| `notes` | Chaîne exacte facultative de 0 à 2 000 caractères; `""` permis et conservé. `None` direct / omission absente, `null` de mapping invalide. | [x] | [x] |

## Règles croisées à vérifier

| Règle | Constructeur et `from_dict` | Registre |
| --- | --- | --- |
| `reversible=true` exige `inverse_contract_id` et `loss_profile=none`. | [x] | [x] |
| `reversible=false` exige `loss_profile` parmi `known_loss`, `lossy`, `unknown` (jamais `none`). | [x] | [x] |
| `loss_profile=known_loss` ou `lossy` exige au moins une perte nommée. | [x] | [x] |
| `loss_profile=none` interdit toute perte nommée. | [x] | [x] |

## État et validations

- [x] Revue statique backend et guide/readiness confirmée; aucun comportement
  n’est attesté.
- [x] Diff final limité au code de types/registre et aux docs; aucun fichier
  schéma JSON, DB ou migration n’est modifié.
- [x] Readiness demeure **NON ÉVALUÉE**, gate fermé; les lacunes imbriquées
  hors de ce périmètre restent ouvertes.
- [ ] **`DEFERRED_USER`** : validation comportementale des champs, nulls,
  sérialisation et quatre règles croisées; aucune exécution n’est faite ici.
- [x] Syntaxe JSON du seul schéma `transform-contract` parsée avec la
  bibliothèque standard; aucun validateur JSON Schema ou test exécuté.
- [x] `git diff --cached --check` passe localement pour cette grille.
- [x] `git diff --check` après intégration au dépôt principal passe.
  Aucun test ni comportement runtime n’a été exécuté.

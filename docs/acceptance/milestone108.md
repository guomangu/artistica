# Revue statique du header `TransformContract` — J108

Cette grille consigne uniquement la revue statique des six champs visés. Elle
ne constitue pas une validation comportementale ni une décision de readiness.

| Champ | Contrat JSON Schema | Constat statique après J108 |
| --- | --- | --- |
| `schema_version` | Constante `1.0.0` | Le constructeur, `from_dict` et le registre exigent la chaîne exacte `1.0.0`. |
| `contract_id` | Chaîne de 1 à 200 caractères | Le constructeur, `from_dict` et le registre exigent une chaîne exacte de cette longueur. |
| `version` | `^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$` | Le constructeur, `from_dict` et le registre partagent le motif; le tri du registre garde cette regex. Zéros initiaux et un seul suffixe `-` ou `+` sont permis; le motif n’est pas SemVer strict. |
| `direction` | Enum `analyze`, `synthesize`, `convert`, `package` | Le constructeur, `from_dict` et le registre exigent une chaîne exacte de cet enum. |
| `description` | Facultatif, chaîne ≤ 10 000; vide permis | `None` direct ou omission du mapping signifie absent; `null` explicite est rejeté. Une chaîne vide est acceptée et conservée par `to_dict`. |
| `parameter_schema_uri` | Facultatif, chaîne, `format: uri-reference` | `None` direct ou omission signifie absent; `null` explicite et types incorrects sont rejetés. Une chaîne vide est acceptée et conservée par `to_dict`. La validation du format URI n’est pas évaluée. |

Le JSON Schema a été parsé avec la bibliothèque standard Python; aucune
validation JSON Schema complète n’a été exécutée. Les contraintes imbriquées
non ciblées — notamment ports, listes, unicité et longueurs des sous-champs —
restent hors scope J108 et ne sont pas déclarées conformes.

## État

- [x] Revue statique du modèle, du parsing, du registre et de la documentation
      limitée aux six champs du tableau.
- [x] La documentation indique que `format: uri-reference` n’est pas évalué et
      garde les écarts imbriqués explicitement ouverts.
- [x] Readiness générale **NON ÉVALUÉE**; gate fermé.
- [x] Aucun test, build, installation, import/runtime OWOW, plugin, média,
      instance Vast, SSH ou GPU n’a été exécuté.
- [ ] **`DEFERRED_USER`** : toute validation comportementale du constructeur,
      `from_dict`/`to_dict`, registre, champs omis/null/vides ou URI.
- [x] `git diff --check 797822d..HEAD` après intégration.

# J127 — validation de `Artifact.created_at`

## Grille de revue statique

| Critère | État | Éléments examinés |
| --- | --- | --- |
| La construction directe d’`Artifact` valide `created_at` avec `_require_string`. | Vérifié statiquement | `src/owow/graph/types.py` : `Artifact.__post_init__` appelle `_require_string(self.created_at, ...)`. |
| `Artifact.from_dict` transmet la valeur brute au constructeur et utilise ainsi le même validateur. | Vérifié statiquement | `Artifact.from_dict` passe `data["created_at"]` à `cls(...)`; le constructeur applique `_require_string`. |
| La clé reste requise et l’erreur d’absence conserve le comportement de l’indexation. | Vérifié statiquement | L’accès direct `data["created_at"]` est conservé; l’absence de clé n’est pas transformée en valeur par défaut. |
| Seules les chaînes Python de type exact sont admises; toute chaîne, y compris `""`, reste valide. | Vérifié statiquement | `_require_string` vérifie `type(value) is str` et ne pose aucune contrainte de longueur. Une autre valeur lève `ValueError`; aucune coercition n’est effectuée. |
| Aucun contrôle du format `date-time` n’est ajouté. | Vérifié statiquement | `src/owow/schemas/artifact.schema.json` déclare `created_at` comme chaîne avec `format: date-time`; le code ciblé vérifie uniquement le type. Avec JSON Schema 2020-12, `format` reste une annotation par défaut, sauf vocabulaire ou configuration d’assertion explicite. |
| Schéma, stockage, DB, migration et dépendances restent inchangés pour J127. | Vérifié par revue du périmètre | Le changement de code ciblé concerne `src/owow/graph/types.py`; aucune évolution de schéma, stockage, DB, migration ou dépendance n’est demandée. |
| `git diff --check bc46d64..HEAD` après intégration principale. | Propre | Vérification statique intégrée. |
| La readiness globale demeure non évaluée et le gate reste fermé. | Vérifié statiquement | `docs/acceptance/framework-readiness.md` conserve le statut global **NON ÉVALUÉ**; aucune preuve comportementale n’est revendiquée. |

## Statut de validation

- Code et documentation : revue statique uniquement.
- Tests, build, import et exécution OWOW/plugin : **DEFERRED_USER**; aucun n’a été lancé pour J127.
- Readiness globale : **NON ÉVALUÉE**; le gate reste fermé.
- Aucune assertion du format `date-time` ni validation comportementale n’est revendiquée.

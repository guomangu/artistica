# J126 — mappings directs d’Artifact

## Grille de revue statique

| Critère | État | Éléments examinés |
| --- | --- | --- |
| `Artifact.__post_init__` applique `_mapping` à `metadata` et `_namespaced_extensions` à `extensions`, comme les parseurs. | Vérifié statiquement | `src/owow/graph/types.py` : `Artifact.__post_init__`, `_mapping`, `_namespaced_extensions` |
| Les mappings sont copiés/canonicalisés dans l’instance via `object.__setattr__`. | Vérifié statiquement | Les deux affectations de `Artifact.__post_init__`; les helpers retournent des `dict` copiés. |
| `metadata` accepte un `Mapping` avec des clés de type `str` exact; son contenu interne reste libre et n’est pas parcouru. | Vérifié statiquement | `_mapping` vérifie le conteneur et les clés, puis copie les valeurs sans les inspecter. |
| `extensions` vérifie les namespaces et exige, pour chaque valeur, un objet `Mapping` à clés `str` exactes. | Vérifié statiquement | `_namespaced_extensions` applique la regex de namespace et `_mapping` à chaque objet d’extension. |
| Les mappings vides restent valides; `None`, les conteneurs incorrects, les clés non textuelles et les structures d’extension invalides lèvent `ValueError`. | Vérifié statiquement | Les helpers rejettent les formes invalides par `ValueError`; une entrée vide est copiée en dictionnaire vide. |
| Le parsing et la sérialisation des valeurs valides gardent leur comportement. | Vérifié par diff statique | Le changement backend J126 ne modifie que `Artifact.__post_init__`; `from_dict` et `to_dict` restent inchangés. |
| Aucun schéma, stockage, DB, migration ou dépendance n’est modifié. | Vérifié statiquement | Diff backend limité à `src/owow/graph/types.py`; audit DB en lecture seule. |
| Documentation architecture/plugin/readiness alignée sur cette portée et ses limites. | Vérifié statiquement | Les docs intégrés distinguent les valeurs internes libres de `metadata` et la validation des objets namespacés d’`extensions`. |
| `git diff --check 6a826e5..HEAD` après intégration principale. | Propre | Vérification statique intégrée. |

## Statut de validation

- Code et périmètre : revue statique uniquement.
- Tests, build, import et exécution OWOW/plugin : **DEFERRED_USER**; aucun n’a été lancé pour J126.
- Readiness globale : **NON ÉVALUÉE**; le gate reste fermé.
- Aucune validation comportementale ou de contenu média n’est revendiquée.

# J128 — validation de `PluginDescriptor`

## Grille de revue statique

| Critère | État | Éléments examinés |
| --- | --- | --- |
| `plugin_id` et `version` exigent des chaînes Python de type exact, sans borne de longueur; `""` reste valide. | Vérifié statiquement | `src/owow/graph/types.py` : `PluginDescriptor.__post_init__` appelle `_require_string`, qui n’ajoute pas de borne. |
| `capabilities` accepte une liste ou un tuple de chaînes exactes, puis est canonicalisé en tuple sans changer l’ordre, les doublons ni la validité d’une collection vide. | Vérifié statiquement | `PluginDescriptor.__post_init__` appelle `_strings`, qui impose les conteneurs et membres exacts puis retourne `tuple(value)`. |
| `entrypoint` absent ou `None` reste permis; toute valeur fournie doit être une chaîne exacte, y compris `""`. | Vérifié statiquement | `__post_init__` valide seulement une valeur non-`None`; `from_dict` transmet `data.get("entrypoint")`, donc omission et null gardent le comportement permis. |
| `enabled` exige un booléen Python de type exact. | Vérifié statiquement | `PluginDescriptor.__post_init__` appelle `_require_boolean`; `from_dict` conserve le défaut `True` et transmet la valeur fournie. |
| `metadata` passe par `_mapping` : conteneur `Mapping`, clés de type `str` exact, copie/canonicalisation; les valeurs internes restent libres. | Vérifié statiquement | `PluginDescriptor.__post_init__` appelle `_mapping`, qui vérifie le mapping et les clés, puis copie les valeurs sans les inspecter. |
| Les valeurs par défaut et omissions restent inchangées; `metadata: null` est rejeté, tandis que `entrypoint: null` est accepté. | Vérifié statiquement | `from_dict` garde ses défauts (`capabilities=[]`, `entrypoint=None`, `enabled=True`, `metadata={}`); `_mapping(None)` lève `ValueError`, l’entrée `entrypoint=None` est acceptée. |
| L’allowlist des clés de premier niveau de `from_dict` reste inchangée. | Vérifié statiquement | `_PLUGIN_DESCRIPTOR_MAPPING_FIELDS` contient les six clés sérialisées et `_closed_mapping` continue de rejeter les clés inconnues. |
| `to_dict` n’est pas modifié : il omet déjà `entrypoint` falsy (dont `""`) et `metadata` vide. | Vérifié par revue statique | Le corps actuel de `PluginDescriptor.to_dict` n’est pas touché par le diff backend J128. |
| Aucun schéma dédié, stockage, DB, migration ou dépendance n’est ajouté ou modifié. | Vérifié statiquement | Le diff intégré J128 ne touche que `src/owow/graph/types.py` et les trois fichiers de documentation; aucun schéma, stockage, DB, migration ou manifeste de dépendances n’est modifié. |
| Documentation architecture/plugin/readiness cohérente avec les règles et leurs limites. | Vérifié statiquement | Les docs intégrées sur `main` décrivent les validations partagées, les défauts, `metadata` ouvert, l’allowlist inchangée et l’absence de schéma dédié. |
| `git diff --check c3c01eb..HEAD` après intégration principale. | Propre | Vérification statique intégrée. |
| `git diff --cached --check` sur la grille. | Propre | Vérification statique autorisée; aucun test automatisé ne fait partie de cette grille. |

## Statut de validation

- Code et documentation : revue statique seulement; aucun comportement à l’exécution n’est attesté.
- Tests, build, import et exécution OWOW/plugin : **DEFERRED_USER**; aucun n’est lancé pour J128.
- Readiness globale : **NON ÉVALUÉE**; le gate reste fermé.
- Aucune validation comportementale n’est revendiquée.

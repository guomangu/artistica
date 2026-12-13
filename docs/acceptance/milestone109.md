# Grille d’acceptation statique — `PluginRef` J109

La revue statique du schéma `transform-contract`, de `PluginRef` dans
`src/owow/graph/types.py` et du guide `docs/usage/plugin-development.md`
confirme les règles ci-dessous. Les objets imbriqués du contrat et leurs
écarts de validation restent ouverts; cette grille ne conclut pas à la
readiness.

| Champ | Schéma | Constructeur direct, mapping et sérialisation — revue statique |
| --- | --- | --- |
| `plugin_id` | Requis, chaîne de 1 à 160 caractères. | Constructeur et `from_dict` exigent une chaîne exacte de 1 à 160 caractères. `to_dict` l’émet toujours. |
| `version` | Requise, chaîne de 1 à 80 caractères, sans motif SemVer. | Constructeur et `from_dict` exigent une chaîne exacte de 1 à 80 caractères; aucune validation de motif SemVer. `to_dict` l’émet toujours. |
| `entrypoint` | Facultatif, chaîne de 1 à 300 caractères si présente. | Le constructeur direct accepte `None` comme absence; `from_dict` accepte l’omission mais rejette `null`. Une valeur présente doit être une chaîne exacte de 1 à 300 caractères. `to_dict` omet `None` et sérialise la valeur présente. |

- [x] Le schéma ferme l’objet `pluginRef` aux propriétés `plugin_id`,
  `version` et `entrypoint`; seuls `plugin_id` et `version` sont requis.
- [x] Le guide confirme la règle générale des chaînes exactes pour `PluginRef`;
  bornes, absence/null et sérialisation ont été vérifiées dans le schéma et le
  code. Revue statique seulement, sans exécution.
- [x] Les écarts de validation des champs imbriqués du `TransformContract`
  restent ouverts et ne sont pas déclarés résolus par J109.
- [x] Readiness générale **NON ÉVALUÉE**; le gate reste fermé.
- [x] Le schéma JSON a été parsé avec la bibliothèque standard Python; sa
  syntaxe est valide.
- [ ] **`DEFERRED_USER`** : vérifier par exécution les cas nominaux et erreurs
  du constructeur direct, de `PluginRef.from_dict` et de `to_dict`.
- [ ] **`DEFERRED_USER`** : aucune preuve de chargement ou d’exécution d’un
  plugin n’est fournie par cette revue statique.

# Grille d’acceptation statique — `Requirements.packages` J117

Revue statique uniquement; cette grille n’atteste aucun comportement exécuté.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| Schéma | Champ facultatif de tableau `packageRequirement`; tableau vide permis, sans contrainte d’unicité ni de tri. | [x] Audit statique |
| Construction directe | Accepte seulement une liste ou un tuple de `PluginRequirement` exacts; canonise en tuple, préserve ordre et doublons; omission/défaut et collection vide valides; `None`, mauvais conteneur ou mauvais membre rejetés. | [x] Revue du code intégré |
| `from_dict` | Omission et liste/tuple vide valides; liste ou tuple accepté, tandis que `null`, chaîne, mapping/dict ou autre conteneur sont rejetés; chaque élément mapping est décodé par `PluginRequirement.from_dict`. | [x] Revue du code intégré |
| `to_dict` | Émet toujours `packages`, y compris quand la collection est vide; ordre et doublons préservés. | [x] Revue du code intégré |
| Portée | `PluginRequirement` lui-même, schéma, DB/migration et dépendances restent inchangés. | [x] Revue statique du diff intégré |

## État

- [x] Revue statique intégrée du modèle, du parseur, du sérialiseur et de la documentation; aucun comportement n’est attesté.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres écarts restent ouverts.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.
- [x] `git diff --check` après intégration au dépôt principal passe.

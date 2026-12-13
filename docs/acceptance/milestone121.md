# Grille d’acceptation statique — `Requirements.notes` J121

Portée : alignement du modèle direct et du parseur avec le schéma; revue
statique uniquement, aucun comportement n’est attesté.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| Schéma | Champ facultatif; éléments chaîne d’au plus 1 000 caractères, sans longueur/tableau minimum ni unicité. Chaînes vides, tableau vide, doublons et ordre permis. | [x] Audit statique |
| Construction directe | Accepte list/tuple de chaînes Python exactes d’au plus 1 000 caractères; chaînes vides, doublons et ordre permis; canonicalisation en tuple. | [x] Revue du modèle intégré |
| `from_dict` | Omission/vide valides; accepte list/tuple; rejette `null`, conteneur invalide, membre non-string et chaîne trop longue. | [x] Revue du parseur intégré |
| `to_dict` | Continue d’omettre `notes` lorsque la collection est vide. | [x] Revue du sérialiseur intégré |
| Portée | Aucun autre champ de `Requirements` ni `PluginRequirement.purpose` changé; aucun schéma, DB/migration ou dépendance modifié. | [x] Revue statique du diff intégré |
| Documentation | Le guide plugin et la readiness décrivent les mêmes règles et le périmètre. | [x] Revue des documents intégrés |

## État

- [x] Revue statique intégrée du modèle, du parseur, du sérialiseur et de la documentation terminée; aucun comportement n’est attesté.
- [x] Readiness **NON ÉVALUÉE**; gate fermé.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.
- [x] `git diff --check` après intégration au dépôt principal passe.

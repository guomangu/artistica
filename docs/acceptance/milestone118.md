# Grille d’acceptation statique — ports d’entrée et de sortie J118

Revue statique seulement; cette grille n’atteste aucun comportement exécuté.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| Schéma | `inputs` et `outputs` requis; chacun est un tableau non vide d’`ArtifactPort`. Aucune unicité n’est exigée. | [x] Audit statique |
| Construction directe | Chaque champ accepte une liste ou un tuple non vide d’instances exactes d’`ArtifactPort`; les valeurs sont canonisées en tuple, ordre préservé; conteneur vide, `None`, mauvais conteneur ou mauvais membre rejetés. | [x] Revue du modèle intégré |
| `from_dict` | Chaque champ accepte une liste ou un tuple non vide de mappings, chaque élément étant décodé par `ArtifactPort.from_dict`; omission, `null`, conteneur vide/invalide et membre invalide rejetés. | [x] Revue du parseur intégré |
| Registre | Le refus existant des collections vides reste cohérent avec le modèle. | [x] Revue statique du registre |
| Portée | Pas d’unicité ajoutée ni de changement des règles d’`ArtifactPort`; aucun schéma, stockage/DB, migration ou dépendance modifié. | [x] Revue statique du diff intégré |
| Documentation | Le guide et la readiness décrivent les mêmes règles et le périmètre ciblé. | [x] Revue des documents intégrés |

## État

- [x] Revue statique intégrée du modèle, du parseur, du registre et de la documentation; aucun comportement n’est attesté.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres écarts restent ouverts.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.
- [x] `git diff --check` après intégration au dépôt principal passe.

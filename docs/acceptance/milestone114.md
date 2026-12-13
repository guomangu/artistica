# Grille d’acceptation statique — `Requirements.capabilities` J114

Revue statique du schéma, du modèle et de la documentation. Aucun comportement
n’a été exécuté.

| Critère | Constat statique | Statut |
| --- | --- | --- |
| Schéma | Champ facultatif; lorsqu’il est présent, tableau d’éléments chaîne de 1 à 160 caractères, sans doublons; tableau vide valide, `null` interdit. | [x] |
| Construction directe | Liste ou tuple de chaînes exactes, non vides et ≤160 caractères; doublons refusés; l’ordre est conservé et la valeur normalisée en tuple. Omission via `Requirements()` donne `()`, tandis que `None` explicite est rejeté. | [x] |
| `from_dict` | Omission et tableau vide acceptés; `null`, types incorrects, chaînes vides/trop longues et doublons rejetés par les mêmes règles que le constructeur. | [x] |
| `to_dict` | Le champ `capabilities` est émis sous forme de tableau, y compris quand il est vide. | [x] |
| Documentation | Le guide plugin et la readiness décrivent les mêmes règles et identifient les champs hors périmètre. | [x] |
| Portée | `TransformContract.capabilities`, `Requirements.notes`, `network`, `gpu`, `packages` et `minimum_memory_mb` restent inchangés. Aucun schéma, stockage/DB, migration ou dépendance modifié. | [x] |

## État

- [x] Vérification statique uniquement; cette grille n’atteste aucun résultat
  d’exécution.
- [x] Readiness **NON ÉVALUÉE**; gate fermé; les autres écarts restent ouverts.
- [ ] **`DEFERRED_USER`** : confirmer par validation comportementale les types,
  bornes, doublons, ordre, normalisation et sérialisation.
- [x] `git diff --check` passe pour cette grille.

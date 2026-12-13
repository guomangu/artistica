# Grille d’acceptation statique — validation des champs `Artifact` J123

Cette grille consigne uniquement une revue statique. Elle ne constitue pas
une validation comportementale.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| Validateur partagé | Construction directe et `Artifact.from_dict` appliquent les mêmes règles pour les champs ciblés. | [x] Revue du code intégré |
| Version | `schema_version` doit être exactement `SCHEMA_VERSION`, soit `1.0.0`. | [x] Revue du code intégré |
| Chaînes | Chaînes Python exactes : `artifact_id` de 1 à 200 caractères, `kind` de 1 à 160, `media_type` de 1 à 200, `format` de 1 à 80; `uri` est non vide. | [x] Revue du code intégré |
| Erreurs | Une valeur invalide lève `ValueError`; aucune coercition ni normalisation n’est appliquée. | [x] Revue du code intégré |
| Hors périmètre explicite | Les assertions de format `uri-reference` et `date-time`, ainsi que les champs imbriqués de `Provenance`, ne sont pas traités ni implicitement validés par J123. | [x] Revue des documents et du code |
| Inchangé | Schéma JSON, `store.py`, DB, migrations et dépendances restent inchangés. | [x] Revue statique du diff intégré |

## État

- [x] Revue statique intégrée du code et des documents terminée; aucun comportement n’est attesté.
- [x] `git diff --check af2bb2f..HEAD` après intégration principale : propre.
- [x] Readiness **NON ÉVALUÉE**; gate fermé.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.

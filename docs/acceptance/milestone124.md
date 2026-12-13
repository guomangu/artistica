# Grille d’acceptation statique — `Provenance` J124

Revue statique seulement; aucun comportement n’est exécuté ni attesté.

| Critère | Contrat à vérifier | Statut |
| --- | --- | --- |
| `origin` | Le schéma le déclare requis et limite les valeurs à `imported` / `generated` / `derived` / `unknown`. Une valeur fournie suit cet enum; par compatibilité, l’omission dans `from_dict` reste acceptée et donne `unknown` (présence du parseur non alignée au schéma). | [x] Audit et revue statique |
| `source_artifact_ids` | Reste requis dans le mapping; construction directe accepte list/tuple de chaînes Python exactes de 1 à 200 caractères, uniques. La collection vide est valide; ordre conservé et tuple canonique. | [x] Revue du modèle et du parseur intégrés |
| Champs optionnels textuels | `transform_run_id` : chaîne exacte de 1 à 200 caractères si fournie; `source_uri` et `imported_at` : chaînes exactes non vides si fournies. Leurs assertions de format `uri-reference` et `date-time` ne sont pas faites. | [x] Revue statique |
| `content_hash_algorithm` | Absent ou `None` permis en construction directe; valeur fournie exactement `sha256`. Mapping omis => `None`; `null` explicite rejeté. Les autres champs optionnels rejettent aussi `null` explicite dans un mapping. | [x] Revue du modèle et du parseur intégrés |
| Erreurs et canonicalisation | Les valeurs invalides lèvent `ValueError`; aucune coercition. Les identifiants source sont canonicalisés en tuple sans changer l’ordre. | [x] Revue du code intégré |
| `Artifact.provenance` | Aucun contrôle de type supplémentaire n’est ajouté au constructeur direct `Artifact`. La validation porte sur `Provenance` elle-même. | [x] Revue de portée |
| Inchangé | Schéma, stockage/`store.py`, DB, migrations et dépendances restent inchangés. | [x] Audit DB en lecture seule |

## État

- [x] Revue statique intégrée du modèle et de la documentation terminée; aucun comportement n’est attesté.
- [x] `git diff --check 6534ad4..HEAD` après intégration principale : propre.
- [x] Readiness **NON ÉVALUÉE**; gate fermé.
- [ ] **`DEFERRED_USER`** : validation comportementale reportée; aucun test n’est exécuté dans ce jalon.
- [x] Aucun test, build, import ou runtime OWOW/plugin lancé.

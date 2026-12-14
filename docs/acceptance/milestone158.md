# J158 — valider le schéma du manifeste d’archive locale

## Portée

J158 ajoute une validation JSON Schema locale du manifeste d’archive déjà lu
par `archive_remote_stage` et de la forme fusionnée destinée à publication.
Cette validation de forme complète les contrôles métier de
`_validate_manifest_and_files` et les vérifications du système de fichiers.
Elle doit précéder tout retour idempotent et toute publication du manifeste.

Cette grille est une revue statique seulement. Aucun test, build, import du
projet, runtime, copie/lecture d’archive, accès fournisseur ou média n’est
autorisé dans ce jalon. Les preuves comportementales restent
**`DEFERRED_USER`**.

## Critères d’acceptation statiques

| Critère | État attendu | Revue statique |
| --- | --- | --- |
| Schéma local | Le schéma `remote-media-archive-manifest.schema.json` reste Draft 2020-12, fermé et dans l’allowlist existante. Aucune nouvelle dépendance n’est ajoutée; l’extra déjà requis est utilisé par le validateur local. | Vérifier le fichier du schéma, l’allowlist et la déclaration de dépendances; parsing JSON seulement. |
| Manifeste existant | Tout manifeste existant lu est validé par `validate_local_schema_instance(...)` et par `_validate_manifest_and_files`, avec les contrôles filesystem existants. | Suivre les appels après lecture/parse dans `archive_remote_stage` et `_publish_manifest`; confirmer que les validations ne remplacent pas les invariants métier ni fichiers. |
| Retour idempotent | Le manifeste existant est conforme au schéma et aux invariants métier/filesystem avant qu’un enregistrement de stage identique puisse retourner `archived` sans écriture. Cela vaut aussi pour un manifeste concurrent relu après collision/no-clobber. | Inspecter chaque retour idempotent, y compris le chemin `FileExistsError`; la validation doit précéder la comparaison/retour. |
| Manifeste fusionné | Après ajout et ordre des stages selon le plan, la forme fusionnée passe le schéma et `_validate_manifest_and_files` avant sérialisation, création temporaire, lien ou remplacement atomique. | Suivre le chemin de fusion jusqu’au premier appel système qui publie; confirmer les deux niveaux de validation. |
| Validator indisponible ou violation | Résultat faux, schéma/extra unavailable, erreur de validateur ou exception inattendue échoue fermé et devient `_ArchiveFailure` générique; aucune chaîne de diagnostic de schéma/instance/chemin n’est divulguée. | Inspecter le wrapper d’appel et les conversions d’exception; confirmer qu’aucune branche continue ni retourne succès. |
| No-clobber et atomicité | La validation ne modifie pas les garanties de publication existantes : nouveau manifeste créé sans écraser un fichier concurrent, manifeste existant remplacé atomiquement seulement après vérification de son identité/octets, temporaires nettoyés en échec. | Relire les branches lien/remplacement, readback, cleanup et vérification d’identité; aucune copie d’archive n’est exécutée. |
| Versions des plans | Compatibilité maintenue avec les versions de plan 1.1.0, 1.2.0 et 1.3.0; la version et les formes existantes du manifeste ne changent pas. | Comparer les enums du schéma et les contrôles/branches versionnés de `archive.py`; vérifier l’absence de migration implicite. |
| Caps et invariants | Caps des tableaux et du manifeste restent inchangés. Le plafond de 10 000 enregistrements de fichier sur le manifeste entier reste contrôlé par le handler, puisqu’un `maxItems` local ne garantit pas cette somme inter-tableaux. Correspondances plan/manifeste, unicité, couverture artefacts/checkpoints, hashes, tailles, chemins sûrs et vérifications de fichiers restent contrôlées par `archive.py`. | Comparer constantes, descriptions du schéma et validations métier/filesystem; distinguer les limites locales de tableau des plafonds globaux. |
| Portée de confiance | La conformité de forme, les hashes et les contrôles filesystem ne constituent pas une signature, une attestation distante ou une preuve d’authenticité/provenance du fournisseur. | Comparer texte du schéma, guide de workflow et audit stockage; supprimer toute affirmation d’authenticité. |
| Benchmark | `Draft202012Validator.check_schema` et `iter_errors` sont cités comme repère conceptuel, licence MIT; aucun bloc de code, schéma ou dépendance n’est copié/ajouté. | Vérifier le benchmark et ses limites/licence, sans recherche ni téléchargement. |
| Scope d’exécution | Aucun test exécutable, build, import, runtime, copie/lecture d’archive, provider, Vast.ai, SSH, média ou réseau n’est lancé. | Confirmer uniquement par historique de travail et les contrôles statiques autorisés. |

## Scénarios comportementaux différés

| Scénario futur | Résultat requis | Statut |
| --- | --- | --- |
| Manifeste existant valide et stage déjà archivé identique | Retour idempotent sans écriture, après validation schéma + métier/filesystem. | `DEFERRED_USER` |
| Manifeste existant invalide au regard du schéma ou des invariants métier/filesystem | Échec générique fermé avant retour idempotent ou copie/publication supplémentaire. | `DEFERRED_USER` |
| Manifeste fusionné avec nouveau stage conforme | Validation schéma + métier/filesystem avant publication atomique; en cas d’erreur aucun manifeste partiel. | `DEFERRED_USER` |
| Validator local ou extra indisponible; validation retourne faux ou lève une erreur | Échec `_ArchiveFailure` générique, sans fuite de détails et sans publication. | `DEFERRED_USER` |
| Collision concurrente pendant création du manifeste | Le manifeste concurrent relu est revalidé avant toute décision idempotente; un stage différent échoue sans clobber. | `DEFERRED_USER` |
| Plans 1.1.0, 1.2.0 et 1.3.0 | Les versions sont toujours acceptées selon leur contrat actuel, sans changer schéma ni caps. | `DEFERRED_USER` |

## Revue statique

- Statut indépendant : **PASS statique**. Le helper J158 fail-closed est appelé
  sur le manifeste existant avant validation métier/filesystem et avant toute
  copie utile; sur le manifeste fusionné avant sa sérialisation/publication; et
  sur un manifeste concurrent relu avant une décision idempotente. Les
  documents distinguent schéma de forme, invariants métier/filesystem et
  absence d'authenticité. L'allowlist, l'extra existant, les versions 1.1–1.3,
  les caps et les garanties atomiques/no-clobber restent cohérents.
- Toute validation de comportement demeure **`DEFERRED_USER`** conformément au
  cahier des charges.

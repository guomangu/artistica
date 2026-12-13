# Grille d’acceptation statique — clés fermées d’Artifact et Provenance J96

Cette grille décrit uniquement la frontière de parsing des mappings
`Artifact` et `Provenance`. Elle distingue les garanties vérifiées par lecture
statique des comportements qui resteront à confirmer après le développement;
ce document n’est pas une suite de tests.

Le futur essai média reste soumis au plafond cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de chaque session et réserve
inclus. Le gate de maturité demeure non évalué et non passé; J96 n’ouvre aucune
instance et ne lit aucun média.

## Clés admises

`Artifact.from_dict` n’accepte que les 15 propriétés du schéma `artifact` :
`schema_version`, `artifact_id`, `kind`, `media_type`, `format`, `uri`,
`size_bytes`, `sha256`, `owner`, `locked`, `overwrite_policy`, `created_at`,
`metadata`, `provenance` et `extensions`.

`Provenance.from_dict` n’accepte que `origin`, `source_artifact_ids`,
`transform_run_id`, `source_uri`, `imported_at` et
`content_hash_algorithm`. Le schéma déclare `origin` et
`source_artifact_ids` requis. Le parseur conserve toutefois la compatibilité
existante : l’omission de `origin` donne `unknown`, tandis que
`source_artifact_ids` reste requis dans le mapping.

Les deux parseurs exigent un `Mapping` avec des clés de type `str` exact. Une
valeur non mapping, une clé non textuelle ou une propriété inconnue provoque
une erreur de parsing. `Artifact.metadata` demeure un objet à contenu libre :
ses clés internes ne sont pas filtrées. Les constructions directes des
dataclasses restent inchangées.

## Critères à confirmer par revue statique intégrée

- [x] `Artifact.from_dict` passe la racine par le helper strict `_mapping`.
- [x] Le parseur d’Artifact rejette les clés inconnues selon l’allowlist exacte
  de 15 propriétés du schéma.
- [x] `Provenance.from_dict` passe son entrée par `_mapping` et rejette toute
  clé inconnue selon l’allowlist exacte de 6 propriétés.
- [x] Le schéma déclare `origin` et `source_artifact_ids` requis; le parseur
  garde le défaut `unknown` si `origin` est omis et exige toujours
  `source_artifact_ids`.
- [x] `Artifact.metadata` conserve son contenu extensible; aucune allowlist
  n’est appliquée aux clés internes de cet objet.
- [x] La restriction des mappings ne modifie pas les constructions directes,
  le schéma ni le stockage.
- [x] Revue statique du code, des clés du schéma, des docs et de cette grille;
  aucun test logiciel n’est ajouté ou exécuté pour J96.

## Vérifications comportementales différées

- [ ] **Différé :** transmettre un Artifact valide, puis une clé inconnue,
  mapping non objet ou clé non-`str`; vérifier acceptation ou erreur attendue.
- [ ] **Différé :** transmettre une Provenance valide, puis une propriété
  inconnue, une clé invalide ou un champ requis absent; vérifier le refus.
- [ ] **Différé :** fournir `metadata` avec des clés arbitraires imbriquées et
  confirmer que son contenu reste libre.
- [ ] **Différé :** confirmer que la construction directe d’Artifact et de
  Provenance n’est pas modifiée.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, lecture ou traitement de média ou
  instance distante; rien de cela n’est exécuté pendant J96.

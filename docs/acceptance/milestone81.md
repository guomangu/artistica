# Grille d’acceptation statique — champs d’artefact non blancs J81

Cette grille consigne la revue statique du schéma, du classement CLI et des
guides opérateur. Elle n’ajoute ni ne revendique de test comportemental.

Le futur clip reste bloqué pendant le développement. Son plafond global,
instance, téléchargements, traitement, transferts, revue et corrections inclus,
reste **5,00 USD tout compris**. J81 ne consulte aucun média, fournisseur ou
instance.

## Contrat et revue statique

- [x] Les champs `role`, `kind`, `media_type` et `format` restent de type chaîne
  avec `minLength: 1`; les chaînes vides sont donc refusées par le schéma.
- [x] Le conditionnel `schema_version=1.3.0` applique `pattern: "\\S"` à
  chacun des quatre champs. Une valeur composée uniquement d’espaces,
  tabulations ou sauts de ligne est une erreur de schéma/code CLI `2`, sans
  nouveau blocker ni check ID.
- [x] Le motif n’introduit pas d’enum ni de normalisation : les valeurs
  personnalisées, les caractères Unicode non blancs et les espaces
  périphériques restent pris en charge; aucune valeur n’est rognée ou
  réécrite.
- [x] Les branches de schéma `1.1.0` et `1.2.0` n’ajoutent pas ces contraintes;
  leur validation historique reste inchangée.
- [x] `artifacts: []` reste valide selon la forme du schéma : ni la propriété
  racine ni le conditionnel `1.3.0` n’imposent `minItems`. Les contrôles
  métier existants du prévol restent distincts.
- [x] Relecture des règles J76–J80 : liens critères/livrables, collisions de
  checkpoints, descriptions de critères et brief `1.3.0`, et provenance des
  composants distants sont conservés.
- [x] Le chemin existant `schema_validation_failed` demeure classé comme erreur
  d’entrée au code `2`; aucun blocker ou check ID J81 n’est ajouté. La
  partition CLI reste de **13 erreurs + 73 actions** disjointe, et les
  **16 check IDs** demeurent inchangés.
- [x] README et guides opérateur décrivent les champs, le rejet au code `2`,
  les chaînes ouvertes, l’absence de normalisation, la compatibilité legacy et
  l’autorisation des drafts sans artefacts. Le plafond de **5,00 USD** est
  conservé.
- [x] Cette vérification est statique uniquement; aucun cas d’exécution n’est
  déclaré passé.

## Vérifications comportementales différées

- [ ] **Différé :** chaîne vide et chaîne composée uniquement de blancs
  refusées pour chacun des quatre champs en `1.3.0`.
- [ ] **Différé :** valeur non blanche Unicode ou valeur personnalisée de
  rôle/type/média/format acceptée, et blancs périphériques préservés.
- [ ] **Différé :** comportement du schéma `1.1.0`/`1.2.0` inchangé et
  `artifacts: []` accepté comme draft, avec les éventuels blockers métier
  habituels au prévol.
- [ ] **Différé :** tests logiciels, build, import/runtime OWOW, API/provider,
  SSH, modèle, téléchargement, média, conversion ou instance cloud; ces actions
  restent hors du développement de J81.

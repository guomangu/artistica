# Grille d’acceptation statique — booléens stricts J88

Cette grille décrit la revue statique des huit champs booléens désérialisés par
`owow.graph.types`. Les vérifications comportementales sont séparées et restent
différées; ce document n’est pas une suite de tests.

Le futur essai concret conserve un plafond cumulatif de **5,00 USD tout
compris**, incluant dépenses historiques, nouveau devis et réserve. J88 ne
demande aucun devis, n’ouvre aucune instance et ne lit aucun média.

## Champs et défauts conservés

| Champ | Schéma / présence | Défaut si omis | Effet déclaré |
| --- | --- | --- | --- |
| `Artifact.locked` | Schéma `boolean`, requis | Aucun | Protection d’immuabilité de l’artefact |
| `ArtifactPort.optional` | Schéma `boolean` | `false` | Caractère optionnel du port |
| `PluginRequirement.optional` | Schéma `boolean` | `false` | Caractère optionnel de la dépendance |
| `Reversibility.reversible` | Schéma `boolean`, requis | Aucun | Déclaration de réversibilité |
| `ExecutionProfile.deterministic` | Schéma `boolean`, requis | Aucun | Déclaration de déterminisme |
| `ExecutionProfile.side_effects` | Schéma `boolean`, requis | Aucun | Déclaration des effets de bord |
| `ExecutionProfile.cacheable` | Schéma `boolean` | `false` | Déclaration d’éligibilité au cache |
| `PluginDescriptor.enabled` | Type interne; aucun schéma de descripteur plugin | `true` | Activation du descripteur dans le registre |

Les valeurs de défaut ci-dessus sont celles des désérialiseurs/dataclasses; les
annotations `default` de JSON Schema ne mutent pas un document. Les quatre
champs requis restent requis.

## Critères statiques à l’intégration

- [ ] Chaque champ n’accepte que les booléens Python exacts `True` et `False`;
  aucun `bool(value)` ne convertit une entrée dans ces désérialiseurs.
- [ ] Les chaînes `"false"` et `"true"`, les entiers `0` et `1`, `null` et tout autre
  type non booléen sont refusés, sans normalisation.
- [ ] L’omission conserve uniquement les défauts existants du tableau; un champ
  requis omis n’obtient pas de nouveau défaut.
- [ ] La construction directe des dataclasses concernées applique la même
  règle stricte et ne permet pas de contourner le désérialiseur.
- [ ] Les chemins de mapping via `TransformContract.from_dict`,
  `PluginRegistry.register` et les adapters atteignent les contrôles stricts
  sans dépendre d’une validation JSON Schema préalable.
- [ ] Les booléens valides gardent leur sens : verrouillage d’artefact,
  optionnalité des ports/dépendances, réversibilité, déclarations d’exécution,
  cacheabilité et activation de plugin.
- [ ] Aucune coercition sans rapport avec ces huit champs, modification de
  schéma, stockage, migration ni changement de sémantique métier valide n’est
  introduit.
- [ ] La revue intégrée vérifie les huit champs, leurs chemins de construction,
  les défauts, `git diff --check` et l’AST du module; aucun test logiciel n’est
  ajouté ou exécuté pour J88.

## Vérifications comportementales différées

- [ ] **Différé :** fournir `true` et `false` à chacun des huit champs et confirmer
  la conservation de la valeur.
- [ ] **Différé :** omettre les champs optionnels et confirmer leurs défauts
  `false` ou `true` selon le tableau; omettre un champ requis et confirmer le
  refus existant.
- [ ] **Différé :** fournir chaînes, `0`/`1`, `null`, listes et objets aux
  `from_dict` et aux constructions directes, puis vérifier un refus propre.
- [ ] **Différé :** confirmer les effets aval sur l’immuabilité, les ports,
  dépendances, réversibilité, exécution, cache et sélection/activation des
  plugins, sans changement pour les valeurs booléennes valides.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, accès ou traitement des médias et
  instance distante; rien de cela n’est exécuté pendant J88.

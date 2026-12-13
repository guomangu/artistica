# Grille d’acceptation statique — sélection des versions J86

Cette grille décrit le contrat attendu pour la sélection implicite d’une
version de plugin ou de contrat. La revue de code et de documentation coche
uniquement les points démontrables statiquement. Les comparaisons de cas réels
restent différées; cette grille ne constitue pas une suite de tests.

Le futur essai concret du clip garde un plafond cumulatif de **5,00 USD tout
compris**, avec les dépenses historiques, le nouveau devis et la réserve. J86
n’accède à aucun média et ne lance aucun travail distant.

## Contrat et forme des versions

Les schémas `transform-contract` et `adapter-manifest` emploient le même motif :

```text
^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$
```

- [ ] Le cœur `major.minor.patch` est comparé comme trois entiers; les zéros
  initiaux autorisés par le schéma n’affectent pas la précédence numérique.
- [ ] Le schéma autorise un suffixe optionnel introduit par `-` ou `+`, suivi
  d’au moins un caractère de `[0-9A-Za-z.-]`. Il autorise certains segments
  vides, tels que `1.2.3-.`, `1.2.3-a..b` et `1.2.3+.`; le comparateur doit
  rester déterministe et ne pas rejeter une chaîne admise par ce motif.
- [ ] `1.2.3+` sans caractère après le séparateur et la forme combinée
  `1.2.3-pre+build` ne correspondent pas au motif actuel; aucun changement de
  schéma n’est introduit pour élargir le format.
- [ ] Pour les formes `-prerelease`, une release du même cœur précède toute
  préversion. Les identifiants sont comparés selon SemVer-like : numériques
  comme nombres (y compris les zéros initiaux), numérique avant non numérique,
  texte lexicalement, puis la séquence la plus courte en cas de préfixe égal.
- [ ] Un suffixe `+build` ne change pas la précédence. Après égalité de
  précédence, la version originale complète est comparée lexicalement de façon
  croissante; la plus grande version lexicale est retenue par la sélection du
  maximum. Ce départage est déterministe et inclut les zéros initiaux et le
  suffixe build.

## Comportement des registres

- [ ] `PluginRegistry.get(plugin_id, version=None)` et
  `TransformRegistry.get(contract_id, version=None)` choisissent la version de
  précédence la plus élevée, avec le départage lexical défini ci-dessus.
- [ ] L’ordre d’enregistrement n’influence pas la version sélectionnée.
- [ ] Une recherche avec `version=` reste une recherche exacte de la chaîne
  enregistrée; elle ne se rabat pas sur une autre version.
- [ ] `TransformRegistry.inverse_for` continue à demander le contrat inverse
  déclaré et utilise le choix implicite le plus élevé si ce contrat existe en
  plusieurs versions.
- [ ] Aucun changement de schéma, dépendance, contrat de transformation,
  comportement de transformation ni règle d’enregistrement n’est introduit.

## Revue statique à l’intégration

- [ ] Comparer le comparateur à la regex des deux schémas et confirmer qu’il
  couvre toutes les chaînes admises sans imposer une validation plus stricte.
- [ ] Confirmer que les deux méthodes `get` utilisent le même ordre de versions,
  qu’un `version=` fourni reste exact et que `inverse_for` hérite du parcours
  implicite.
- [ ] Vérifier que les versions avec zéros initiaux sont converties
  numériquement pour la précédence, puis départagées par la chaîne originale
  seulement à précédence égale.
- [ ] Relire les docs et confirmer qu’elles précisent le motif réel (suffixe
  `-...` OU `+...`, pas de combinaison), le départage lexical et ses limites.
- [ ] Contrôle statique seulement : diff-check et parsing AST du module si
  modifié. Aucun test logiciel, build, import/runtime OWOW n’est ajouté ou
  lancé.

## Vérifications comportementales différées

- [ ] **Différé :** comparer numériquement `1.9.0` et `1.10.0`, puis les versions
  de préversion `alpha.2` et `alpha.10`, les chaînes textuelles, le préfixe
  `alpha`/`alpha.1` et une release face à sa préversion.
- [ ] **Différé :** permuter l’ordre d’enregistrement des mêmes plugins et
  contrats, et vérifier que le choix implicite ne change pas.
- [ ] **Différé :** comparer des versions de précédence égale avec build et
  zéros initiaux pour vérifier le départage lexical complet.
- [ ] **Différé :** vérifier des suffixes permis mais atypiques (`-.`, `-a..b`,
  `+.`) et confirmer que le comparateur ne lève pas d’erreur.
- [ ] **Différé :** vérifier les recherches exactes, la résolution d’inverse et
  l’absence de changement aux transformations.
- [ ] **Différé :** tests, build, import/runtime OWOW, API ou SSH/Vast.ai,
  téléchargements, modèles, accès ou traitement des médias et instance
  distante; rien de cela n’est exécuté pendant le développement.

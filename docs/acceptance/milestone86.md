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

- [x] Le cœur `major.minor.patch` est comparé numériquement; les zéros
  initiaux autorisés par le schéma n’affectent pas la précédence numérique.
- [x] Le schéma autorise un suffixe optionnel introduit par `-` ou `+`, suivi
  d’au moins un caractère de `[0-9A-Za-z.-]`. Il autorise certains segments
  vides, tels que `1.2.3-.`, `1.2.3-a..b` et `1.2.3+.`; le comparateur doit
  rester déterministe et ne pas rejeter une chaîne admise par ce motif.
- [x] Le `$` final est interprété selon ECMA-262 sans flag multiline; le
  terminateur final potentiel n’est pas admis dans ce contrat, ce qui concorde
  avec le `fullmatch`/`\Z` du parseur.
- [x] `1.2.3+` sans caractère après le séparateur et la forme combinée
  `1.2.3-pre+build` ne correspondent pas au motif actuel; aucun changement de
  schéma n’est introduit pour élargir le format.
- [x] Pour les formes `-prerelease`, une release du même cœur précède toute
  préversion. Les identifiants sont comparés selon SemVer-like : numériques
  comme nombres (y compris les zéros initiaux), numérique avant non numérique,
  texte lexicalement, puis la séquence la plus courte en cas de préfixe égal.
- [x] Un suffixe `+build` ne change pas la précédence. Après égalité de
  précédence, la version originale complète est comparée lexicalement de façon
  croissante; la plus grande version lexicale est retenue par la sélection du
  maximum. Ce départage est déterministe et inclut les zéros initiaux et le
  suffixe build.

## Comportement des registres

- [x] `PluginRegistry.get(plugin_id, version=None)` et
  `TransformRegistry.get(contract_id, version=None)` choisissent la version de
  précédence la plus élevée, avec le départage lexical défini ci-dessus.
- [x] L’ordre d’enregistrement n’influence pas la version sélectionnée.
- [x] Une recherche avec `version=` reste une recherche exacte de la chaîne
  enregistrée; elle ne se rabat pas sur une autre version.
- [x] `TransformRegistry.inverse_for` continue à demander le contrat inverse
  déclaré et utilise le choix implicite le plus élevé si ce contrat existe en
  plusieurs versions.
- [x] Aucun changement de schéma, dépendance, contrat de transformation,
  comportement de transformation ni règle d’enregistrement n’est introduit.

## Revue statique à l’intégration

- [x] Comparer le comparateur à la regex des deux schémas et confirmer qu’il
  couvre toutes les chaînes admises sans imposer une validation plus stricte.
- [x] Examiner la correspondance entre `$` du motif ECMA-262 sans flag
  multiline et l’ancrage `\Z` du parseur; aucun écart n’est identifié pour les
  versions validées par les schémas.
- [x] Confirmer que les deux méthodes `get` utilisent le même ordre de versions,
  qu’un `version=` fourni reste exact et que `inverse_for` hérite du parcours
  implicite.
- [x] Vérifier que les versions avec zéros initiaux sont comparées
  numériquement pour la précédence, puis départagées par la chaîne originale
  seulement à précédence égale.
- [x] Vérifier que les segments décimaux de longueur non bornée par le schéma
  sont comparés par longueur et chiffres normalisés, sans conversion en entier
  Python arbitrairement long.
- [x] Relire les docs et confirmer qu’elles précisent le motif réel (suffixe
  `-...` OU `+...`, pas de combinaison), le départage lexical et ses limites.
- [x] Contrôle statique seulement : diff-check et parsing AST du module si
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
- [ ] **Différé :** comparer des composants majeurs ou des identifiants
  numériques de préversion extrêmement longs sans provoquer de conversion
  en entier dépendante de la limite de chiffres de l’environnement.
- [ ] **Différé :** vérifier des suffixes permis mais atypiques (`-.`, `-a..b`,
  `+.`) et confirmer que le comparateur ne lève pas d’erreur.
- [ ] **Différé :** vérifier les recherches exactes, la résolution d’inverse et
  l’absence de changement aux transformations.
- [ ] **Différé :** tests, build, import/runtime OWOW, API ou SSH/Vast.ai,
  téléchargements, modèles, accès ou traitement des médias et instance
  distante; rien de cela n’est exécuté pendant le développement.

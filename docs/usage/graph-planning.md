# Lire un plan de transformations

Le planificateur produit un `PlanResult` à partir d'artefacts connus, d'une
cible et d'une politique de ressources. La présentation de ce résultat est
pure : elle affiche les étapes, prérequis, pertes, coûts et blocages sans
charger de plugin, lire ou modifier des fichiers, ni exécuter une
transformation.

Exemple conceptuel (pseudocode; aucune commande n'est lancée) :

```python
plan = planner.plan(source_artifacts, target, resource_policy)
print(format_plan(plan))
```

Un résultat bloqué explique la capacité, le plugin, le format ou la ressource
manquante. « Coût non estimé » ne signifie pas que l'opération est gratuite.
Un plan prêt à examiner n'est pas encore une autorisation d'exécution. Les
opérations réseau, GPU ou payantes nécessitent une politique explicite; aucune
conversion inverse n'est supposée sans contrat inverse déclaré.

## Choisir l'ordre des routes

Une politique de ressources peut demander un ordre de comparaison avec
`route_priorities`. L'ordre est lexicographique : la première métrique tranche
quand elle diffère, et la suivante ne départage que les égalités. Aucun score
pondéré n'est calculé.

```json
{
  "max_memory_mb": 16384,
  "allow_network": false,
  "allow_gpu": false,
  "max_external_cost_minor_units": 0,
  "route_priorities": [
    "blockers",
    "preservation",
    "external_cost",
    "duration",
    "peak_memory",
    "steps"
  ]
}
```

Les valeurs permises sont `blockers`, `preservation`, `external_cost`,
`duration`, `peak_memory` et `steps`; la liste doit contenir de 1 à 6 valeurs
uniques. Elle peut en sélectionner un sous-ensemble; les critères omis ne sont
pas ajoutés implicitement. Seul le champ omis conserve l'ordre historique
`blockers`, `external_cost`, `duration`; une valeur explicite `[]` ou `null`
est invalide. Le résultat
présente l'ordre appliqué dans `selection_priorities`, y compris quand il vient
de cette valeur par défaut. Les égalités restantes sont départagées par une clé
canonique des étapes, identités/versions de contrats et plugins, ports appariés
et IDs des entrées, pas par l'ordre d'enregistrement.

`blockers` minimise le nombre de blockers. `preservation` minimise dans cet
ordre le nombre d'étapes non réversibles, le rang de perte le plus grave, la
somme des rangs puis le nombre de pertes déclarées. Les rangs sont `none=0`,
`known_loss=1`, `lossy=2`, `unknown=3`. Ces priorités utilisent les déclarations
des contrats et ne changent pas leur sens ni leur fiabilité.

`external_cost` compare les coûts externes déclarés seulement s'ils sont
comparables selon la devise de la politique; un coût absent ou incomparable
est classé après les coûts comparables. Aucun coût n'est inventé. `duration`
additionne les durées `estimated_seconds`; une durée absente compte actuellement
pour zéro, ce qui peut favoriser un contrat incomplet. `peak_memory` est le
maximum par étape de la plus grande valeur entre mémoire minimale requise et
mémoire de pointe déclarée; une valeur absente compte pour zéro et on ne somme
pas la mémoire séquentielle. `steps` minimise le nombre d'étapes.

Par exemple, placer `preservation` avant `external_cost` fait préférer une
route déclarée plus réversible même si elle coûte davantage; le coût départage
ensuite les routes de préservation équivalente. Les blockers et les vérifications
de ressources restent effectifs : un ordre de préférence ne débloque pas une
étape interdite ou incompatible. Ce mécanisme est inspiré conceptuellement par
les poids de chemin choisis par l'appelant dans
[NetworkX](https://networkx.org/documentation/stable/reference/algorithms/shortest_paths.html)
(licence BSD 3 clauses); OWOW n'en reprend ni code ni dépendance.

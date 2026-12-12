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

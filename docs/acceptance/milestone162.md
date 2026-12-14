# J162 — borner les aperçus des détails opérateur

## Portée

Les détails de rapports opérateur n'ont besoin que d'un aperçu de collections.
J162 évite de matérialiser entièrement une grande collection pour afficher cet
aperçu ou calculer certains comptes. Le changement concerne les chemins de
détail de `_safe_detail`, `losses_count` et `_format_format_ids`; il ne prétend
pas borner toutes les collections traitées par la présentation.

Cette grille consigne une revue statique. Aucun test, build, import du projet,
runtime OWOW, média, archive, commande `archive-stage`, fournisseur, Vast.ai,
SSH, modèle, téléchargement ou GPU n'est exécuté. La preuve comportementale
reste **`DEFERRED_USER`**.

## Critères d'acceptation statiques

| Critère | Résultat requis | Vérification |
| --- | --- | --- |
| Itération bornée | Un aperçu de 20 éléments consomme au plus 21 éléments, le dernier servant de lookahead. | Revue statique des helpers et de chaque appel ciblé; pas d'exécution de l'itérable. |
| Rendu des collections | Au plus 20 premiers éléments sont rendus; une ellipse est ajoutée si le lookahead établit la troncature. | Vérifier les chemins `_safe_detail` et `_format_format_ids` sans changer les limites de confidentialité. |
| Ordre et secrets | Les séquences conservent leur ordre; les clés sensibles et valeurs omises restent filtrées selon les règles actuelles. Les ensembles suivent leur itérateur, sans ordre trié promis. | Comparer les contrôles de liste blanche et le formatage avant/après. |
| Compte de pertes avec taille | `list`, `tuple`, `set` et `frozenset` conservent leur compte exact sans parcourir ni recopier tous leurs membres pour ce compte. | Inspection des branches `Sized` et de la production de `losses_count`. |
| Compte de pertes sans taille | Un iterable non `Sized` est consommé jusqu'à 21 éléments au maximum : compte exact s'il finit au plus à 20, sinon libellé borné `20+`. | Inspection du lookahead et de l'arrêt immédiat après le 21e élément. |
| État de troncature | Une grande collection séquentielle conserve le rendu des 20 premiers éléments et l'ellipse; aucun aperçu n'alloue une liste de la taille totale. | Vérifier les chemins de preview et l'absence de `list(value)` avant la coupe. |
| Limite de portée | La documentation ne promet pas que toute la présentation ou le rapport fourni soit borné par ce changement. | Comparer le guide opérateur et le périmètre des fonctions modifiées. |
| Validation statique | `git diff --check` et analyse AST sans import peuvent être utilisés; aucun test ou runtime n'est exécuté. | Consigner uniquement ces contrôles statiques. |

## Limites

Le compte `20+` pour un iterable non redimensionnable est un minimum, pas son
compte exact. La limite du rendu ne garantit pas que la source de l'itérable,
le rapport en mémoire ou les autres chemins de présentation soient petits. Les
ensembles n'ont pas d'ordre stable défini par ce contrat.

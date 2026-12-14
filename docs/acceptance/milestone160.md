# J160 — actualiser le guide opérateur sur l’archive J158

## Portée

Ce jalon corrige dans `docs/usage/operator.md` l’affirmation selon laquelle
`remote-plan archive-stage` ne valide pas automatiquement le manifeste
d’archive. J158 a ajouté l’appel au validateur JSON Schema local sur trois
chemins : le manifeste préexistant avant un retour idempotent, le manifeste
fusionné avant sa publication atomique, et le manifeste relu après une collision
avant toute décision idempotente.

La grille et le guide sont examinés statiquement. Aucun test, build, import du
projet, runtime, commande `archive-stage`, accès aux médias ou archives,
fournisseur, Vast.ai, SSH, modèle, téléchargement ou GPU n’est autorisé pour
J160. Le comportement reste **`DEFERRED_USER`**.

## Critères d’acceptation statiques

| Critère | Résultat requis | Vérification statique |
| --- | --- | --- |
| État actuel | Le guide décrit les trois chemins de validation introduits par J158 et ne dit plus que le manifeste produit échappe à la validation. | Comparer `operator.md` avec `milestone158.md`, `framework-readiness.md`, l’audit de stockage et le guide du workflow. |
| Schéma et invariants | Le schéma fermé valide la forme JSON; `_validate_manifest_and_files` et les vérifications filesystem conservent les invariants métier, inter-champs et sur les fichiers. | Revue documentaire et inspection read-only des appels décrits; aucune archive n’est lue ou manipulée. |
| Échec fermé | Manifeste invalide, validateur en erreur ou indisponible : l’opération échoue avec une erreur d’archive générique, sans contourner le contrôle. | Vérifier les formulations du guide et les critères de J158. |
| Dépendance | `jsonschema` est fourni par l’extra optionnel `.[remote-preflight]`; aucune dépendance obligatoire n’est ajoutée au noyau. | Comparer le guide et la déclaration existante des extras, sans installation/import. |
| Portée de confiance | Ni conformité au schéma, ni hashes, ni vérifications filesystem ne sont présentés comme une signature ou une preuve d’authenticité. | Recherche et revue des formulations dans les documents indiqués. |
| Historique | Les mentions J133/J134 demeurent des constats datés de leur état historique et ne sont pas réécrites comme faits actuels. | Vérifier que les grilles J133/J134 restent inchangées. |
| Readiness et budget | Les sept états restent **Non évalué**, le gate demeure fermé, les vérifications comportementales restent **`DEFERRED_USER`** et le plafond cumulatif clip reste **5,00 USD**. | Comparer readiness et les critères documentés; aucune condition ni somme n’est reclassée. |

## Résultat de revue

La validation documentaire peut recevoir **PASS statique** uniquement après
revue indépendante et `git diff --check`. Ce résultat ne démontre ni l’exécution
de la commande, ni la validité comportementale des manifestes, ni leur
authenticité. Toutes les validations comportementales restent
**`DEFERRED_USER`**.

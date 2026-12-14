# J169 — normaliser borné du plan Runtime

## Critères d’acceptation statiques

La revue vérifie que l’entrée directe de `RuntimeEngine.execute()` est
normalisée avant toute vérification/ouverture d’artefact source, activation de
plugin ou entrée de handler. La normalisation accepte les `PlanResult` et les
mappings JSON ordinaires, suit les objets `to_dict()` dans le budget et refuse
les cycles sans sérialiser le plan brut dans le blocker.

Le contrat local de normalisation borne la structure à 100 000 nœuds, à une
profondeur maximale de 32, et aux clés/valeurs textuelles à un total maximal de
8 Mio en UTF-8. Après normalisation, la taille exacte de `canonical_json_bytes`
est vérifiée et ne dépasse pas 8 Mio, comme `_MAX_PLAN_BYTES` du parseur de
`OperatorService`. Tout dépassement, cycle ou échec de normalisation est
refusé fermé avec un résultat générique bloqué, sans contenu du plan. Cette
limite ne s’étend pas aux paramètres ou sorties de transformations.

La revue confirme que l’ordre et la forme des plans ordinaires sont conservés,
que le hash `not_ready` reste celui des mêmes octets canoniques (J168), et que
les changements J167/J168 et le stockage ne sont pas altérés. Elle utilise
uniquement lecture de code, `git diff --check` et analyse AST sans import.
Aucun test, build, import du projet, CLI, runtime, média, réseau, fournisseur,
Vast.ai, SSH, modèle, téléchargement ou GPU n’est exécuté.

La preuve comportementale reste **`DEFERRED_USER`**. La maturité demeure
**Non évalué**, le gate reste fermé et le budget cumulatif du clip reste
**5,00 USD**.

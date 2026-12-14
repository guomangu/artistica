# J169 — normaliser borné du plan Runtime

## Critères d’acceptation statiques

La revue vérifie que l’entrée directe de `RuntimeEngine.execute()` est
normalisée avant toute vérification/ouverture d’artefact source, activation de
plugin ou entrée de handler. La normalisation accepte les `PlanResult` connus
et les graphes de données JSON utilisant uniquement les conteneurs builtin
exacts `dict`, `list` et `tuple`; les mappings/conteneurs personnalisés et
leurs sous-classes sont refusés. Pour un `PlanResult`, elle inspecte sans
matérialisation son graphe de dataclasses connues avant l’appel à `to_dict()`.
Pour une entrée JSON autonome, les valeurs sont copiées récursivement dans le
budget; les dataclasses et serialiseurs `to_dict()` arbitraires y sont refusés.
Les cycles sont refusés sans sérialiser le plan brut dans le blocker.

Le chemin du plan lu depuis un fichier doit appliquer le même préflight après
la limite d’octets et le parsing JSON, mais avant tout accès au registre ou
toute activation d’un plugin avec consentement. `RuntimeEngine` conserve sa
propre validation pour les appels directs qui contournent `OperatorService`;
aucun des deux chemins ne doit considérer l’autre comme sa seule garde.

Le contrat local de normalisation borne la structure à 100 000 nœuds, à une
profondeur maximale de 32, et aux clés/valeurs textuelles à un total maximal de
8 Mio en UTF-8. Le contrôle préliminaire des `PlanResult` emploie un budget
partagé avant `to_dict()`; la forme produite est ensuite normalisée et la taille
exacte de `canonical_json_bytes` vérifiée, plafonnée à 8 Mio, comme
`_MAX_PLAN_BYTES` de `OperatorService`. Ces limites doivent être appliquées
dans les deux chemins. Les chaînes Unicode invalides et les entiers dont la
représentation décimale dépasserait le budget sont refusés avant conversion
coûteuse. Tout dépassement, cycle ou échec de normalisation est refusé fermé
sans contenu du plan : l’appel direct à `RuntimeEngine` renvoie un résultat
`blocked` générique, tandis que `OperatorService` rejette un plan fichier par
une `ValueError` générique avant l’accès au registre. Cette limite ne s’étend
pas aux paramètres ou sorties de transformations.

La revue confirme que l’ordre et la forme des plans ordinaires sont conservés,
que le hash `not_ready` reste celui des mêmes octets canoniques (J168), et que
les changements J167/J168 et le stockage ne sont pas altérés. Elle utilise
uniquement lecture de code, `git diff --check` et analyse AST sans import.
Aucun test, build, import du projet, CLI, runtime, média, réseau, fournisseur,
Vast.ai, SSH, modèle, téléchargement ou GPU n’est exécuté.

La preuve comportementale reste **`DEFERRED_USER`**. La maturité demeure
**Non évalué**, le gate reste fermé et le budget cumulatif du clip reste
**5,00 USD**.

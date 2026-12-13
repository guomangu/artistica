# Grille d’acceptation statique — clés fermées des contrats J97

Cette grille fixe les cas à revoir pour les mappings de la hiérarchie
`TransformContract`. Elle n’est pas une suite de tests et ne prétend pas
confirmer le comportement à l’exécution. Le schéma `transform-contract`
déclare les objets ci-dessous fermés (`additionalProperties: false`); leur
parseur doit rejeter toute propriété non listée dans la colonne « Clés admises ».

Le futur essai média reste soumis au budget cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de chaque session et réserve
inclus. Le gate de maturité demeure non évalué et non passé. J97 n’exécute aucun
test, build, import/runtime OWOW, API ou SSH, modèle, téléchargement, média ou
instance distante.

## Propriétés fermées du schéma

| Objet (`from_dict`) | Clés admises | Cas négatif différé |
| --- | --- | --- |
| `TransformContract` | `schema_version`, `contract_id`, `version`, `plugin`, `direction`, `inputs`, `outputs`, `capabilities`, `requirements`, `cost_profile`, `reversibility`, `execution`, `description`, `parameter_schema_uri`, `extensions` | Ajouter une clé inconnue à la racine |
| `PluginRef` | `plugin_id`, `version`, `entrypoint` | Ajouter une clé inconnue sous `plugin` |
| `ArtifactPort` (`port`) | `port_id`, `role`, `kinds`, `media_types`, `formats`, `min_artifacts`, `max_artifacts`, `optional` | Ajouter une clé inconnue à un port d’entrée ou de sortie |
| `Requirements` | `capabilities`, `packages`, `network`, `gpu`, `minimum_memory_mb`, `notes` | Ajouter une clé inconnue sous `requirements` |
| `PluginRequirement` (`packageRequirement`) | `name`, `version_constraint`, `optional`, `purpose` | Ajouter une clé inconnue à un élément de `packages` |
| `CostProfile` (`costProfile`) | `estimated_seconds`, `peak_memory_mb`, `external_cost_minor_units`, `currency`, `estimate_basis` | Ajouter une clé inconnue sous `cost_profile` |
| `Reversibility` | `reversible`, `inverse_contract_id`, `loss_profile`, `losses`, `notes` | Ajouter une clé inconnue sous `reversibility` |
| `ExecutionProfile` (`execution`) | `deterministic`, `output_policy`, `side_effects`, `cacheable`, `timeout_seconds` | Ajouter une clé inconnue sous `execution` |

Ces listes reprennent les propriétés déclarées dans
`src/owow/schemas/transform-contract.schema.json`. Un mapping valide avec ses
champs requis et ses propriétés optionnelles conformes est le cas positif pour
chaque ligne; les règles de type, limites et conditions du schéma restent
applicables séparément.

## Frontière d’extensibilité

- Le schéma impose à `TransformContract.extensions` des noms de clés
  namespacés et des valeurs objet. Le parseur Python appelle seulement
  `_mapping` : il exige un mapping externe aux clés `str` et conserve leurs
  valeurs, sans vérifier le motif des noms ni le type de ces valeurs.
- `Artifact.metadata` est extensible selon `artifact.schema.json` et ne fait
  pas partie de cette hiérarchie. Son parseur exige seulement un mapping aux
  clés `str`; il ne valide pas les contraintes internes d’un schéma.
- `PluginDescriptor.metadata` est également hors de cette hiérarchie. Son
  parseur exige seulement un mapping aux clés `str`, sans validation interne.
- Les allowlists J97 ferment les noms des propriétés des objets du contrat;
  elles ne s’appliquent pas au contenu des valeurs extensibles.
- L’absence de vérification par le parseur Python du motif et du type des
  valeurs de `extensions` est un écart préexistant entre validation de schéma
  et parsing modèle, hors du périmètre J97. J97 ne prétend pas effectuer une
  validation JSON Schema complète.

## Revue statique à effectuer après intégration

- [x] Lecture de `transform-contract.schema.json` : la racine et les sept
  définitions imbriquées du tableau ferment les propriétés inconnues.
- [x] Comparaison documentaire des champs ci-dessus avec `properties` dans le
  schéma; aucun schéma n’est à modifier pour J97.
- [x] Revue statique après fusion : les huit `from_dict` de la hiérarchie
  appellent `_closed_mapping` avec leur allowlist dédiée. Cela confirme la
  présence du contrôle dans le code, pas son comportement à l’exécution.
- [ ] Les mappings conformes au schéma gardent leur chemin de parsing valide;
  les erreurs de propriétés inconnues ne désactivent pas les validations
  existantes de type, bornes ou champs requis.
- [x] Revue statique : `TransformContract.from_dict` transmet `extensions` à
  `_mapping`, hors de l’allowlist fermée; les valeurs du mapping sont
  conservées sans validation de leur motif ou type.
- [ ] Le comportement des constructors directs, du planner et du stockage est
  confirmé inchangé à l’exécution.
- [x] `git diff --check 21c3a96..HEAD`, parsing JSON du schéma, AST Python et
  comparaison AST des huit allowlists avec les huit listes `properties` ont
  été vérifiés après fusion. Ces contrôles sont statiques.
- [ ] Aucun test logiciel n’est ajouté ou exécuté pendant J97.

## Vérifications comportementales différées

- [ ] **Différé :** transmettre un mapping valide pour chaque modèle et
  confirmer son acceptation par `from_dict`.
- [ ] **Différé :** répéter ces cas en ajoutant une propriété inconnue à chacun
  des huit niveaux, d’abord isolément puis dans les sous-objets imbriqués; le
  parseur doit signaler une erreur.
- [ ] **Différé :** confirmer la conservation des valeurs d’extension via le
  parseur Python; ne pas en déduire qu’il valide leurs noms ou types selon le
  schéma.
- [ ] **Différé :** lors d’une phase utilisant un validateur JSON Schema,
  vérifier séparément que les clés d’extension respectent le motif et que
  leurs valeurs sont des objets, comme l’exige le schéma. Ce contrôle n’est
  pas réalisé par `TransformContract.from_dict`.
- [ ] **Différé :** confirmer que `Artifact.metadata` et
  `PluginDescriptor.metadata` conservent leur contenu sans attribuer au
  parseur une validation interne de schéma.
- [ ] **Différé :** confirmer que les constructions directes, le planner et le
  stockage conservent leur sémantique actuelle.
- [ ] **Différé :** lancer la suite de tests et les essais d’intégration
  uniquement après validation explicite de la maturité du framework.

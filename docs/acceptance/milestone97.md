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

- `TransformContract.extensions` accepte les clés d’extension qualifiées
  conformes au motif du schéma et des valeurs objet. Ce n’est pas une propriété
  inconnue du contrat.
- `Artifact.metadata` est extensible selon `artifact.schema.json` et ne fait
  pas partie de cette hiérarchie.
- `PluginDescriptor.metadata` est également hors de cette hiérarchie; son
  contenu reste soumis à son contrat propre.
- Les allowlists s’appliquent aux noms des propriétés de chaque objet fermé,
  pas aux clés contenues dans une valeur explicitement extensible.

## Revue statique à effectuer après intégration

- [x] Lecture de `transform-contract.schema.json` : la racine et les sept
  définitions imbriquées du tableau ferment les propriétés inconnues.
- [x] Comparaison documentaire des champs ci-dessus avec `properties` dans le
  schéma; aucun schéma n’est à modifier pour J97.
- [ ] `from_dict` refuse une propriété non admise à chacun des huit niveaux,
  y compris lorsqu’elle se trouve dans un enfant imbriqué.
- [ ] Les mappings conformes au schéma gardent leur chemin de parsing valide;
  les erreurs de propriétés inconnues ne désactivent pas les validations
  existantes de type, bornes ou champs requis.
- [ ] Les valeurs d’extension autorisées restent conservées; les constructors
  directs, le planner et le stockage ne changent pas.
- [ ] `git diff --check`, parsing JSON du schéma et AST Python ont été revus
  après fusion. Aucun résultat n’est coché avant cette revue.
- [ ] Aucun test logiciel n’est ajouté ou exécuté pendant J97.

## Vérifications comportementales différées

- [ ] **Différé :** transmettre un mapping valide pour chaque modèle et
  confirmer son acceptation par `from_dict`.
- [ ] **Différé :** répéter ces cas en ajoutant une propriété inconnue à chacun
  des huit niveaux, d’abord isolément puis dans les sous-objets imbriqués; le
  parseur doit signaler une erreur.
- [ ] **Différé :** confirmer la conservation d’une extension valide et le
  rejet de ses formes hors contrat, sans fermer son espace de noms légal.
- [ ] **Différé :** confirmer que les constructions directes, le planner et le
  stockage conservent leur sémantique actuelle.
- [ ] **Différé :** lancer la suite de tests et les essais d’intégration
  uniquement après validation explicite de la maturité du framework.

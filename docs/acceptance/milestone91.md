# Grille d’acceptation statique — objets stricts dans les mappings J91

Cette grille suit les parseurs d’objets dans `owow.graph.types`. Elle distingue
les garanties visibles par revue de code et de schéma des vérifications
comportementales qui restent différées. Elle n’est pas une suite de tests.

Le futur essai concret reste soumis à un plafond cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de chaque session et réserve
inclus. Le gate de maturité reste non évalué et non passé; J91 n’ouvre aucune
instance et ne lit aucun média.

## Contrat à vérifier

- `_mapping` accepte une valeur `Mapping` et exige que chaque clé soit une
  chaîne Python exacte (`type(key) is str`). Un non-Mapping ou une clé de tout
  autre type doit échouer sans fabriquer un objet vide.
- Pour les propriétés objet facultatives, seule l’absence conserve le défaut
  vide ou le défaut dataclass. `null`, les scalaires, listes et autres types
  explicites doivent échouer.
- `Requirements` et `CostProfile` distinguent l’absence du champ au moyen du
  sentinel `_UNSET`: absence => instance par défaut; valeur présente mais
  invalide, dont `null` => erreur.
- Les objets valides gardent leur contenu et leur interprétation; aucune règle
  métier, schéma ou stockage n’est modifié.

## Call sites concernés

| Propriété | Présence | Résultat attendu |
| --- | --- | --- |
| `Artifact.provenance` | Requise | Absence reste une erreur; `null`/type invalide échoue dans le parseur objet |
| `Artifact.metadata` | Facultative | Absence => mapping vide; `null`/type invalide échoue |
| `Artifact.extensions` | Facultative | Absence => mapping vide; `null`/type invalide échoue |
| `TransformContract.requirements` | Facultative | Absence => `Requirements()`; `null`/type invalide échoue |
| `TransformContract.cost_profile` | Facultative | Absence => `CostProfile()`; `null`/type invalide échoue |
| `TransformContract.extensions` | Facultative | Absence => mapping vide; `null`/type invalide échoue |
| `PluginDescriptor.metadata` | Facultative/interne | Absence => mapping vide; `null`/type invalide échoue |

## Critères statiques à l’intégration

- [x] `_mapping` accepte des objets `Mapping` et renvoie une copie de leurs
  entrées sans transformer les clés ou valeurs.
- [x] `_mapping` refuse les valeurs qui ne sont pas `Mapping` et les mappings
  comportant une clé dont le type n’est pas exactement `str`.
- [x] `Artifact.provenance` reste requis; sa propriété n’est pas remplacée par
  une valeur par défaut quand elle est absente.
- [x] Les sous-objets facultatifs (`metadata`/`extensions`) gardent leur défaut
  vide lorsque la clé est omise, et les valeurs `null` ou d’autre type passent
  par le parseur strict plutôt que par un défaut silencieux.
- [x] `TransformContract.requirements` et `cost_profile` utilisent `_UNSET` pour
  distinguer l’absence, qui garde les défauts dataclass, d’une valeur présente
  invalide, dont `null`, qui échoue.
- [x] Les call sites `Artifact`, `TransformContract` et `PluginDescriptor`
  appliquent les mêmes règles à tous les objets facultatifs visés.
- [x] Les schémas, le stockage, le contenu des objets valides et les règles
  métier restent inchangés.
- [x] La documentation décrit la frontière absence/null et le gate de maturité
  reste non évalué.
- [x] Revue statique intégrée : call sites, absence/null, schémas pertinents,
  `git diff --check` et AST du module sont relus. Aucun test logiciel n’est
  ajouté ou exécuté pour J91.

## Vérifications comportementales différées

- [ ] **Différé :** transmettre un dict valide et d’autres implémentations
  `Mapping` avec clés `str` exactes et confirmer que l’objet est conservé.
- [ ] **Différé :** essayer les valeurs racines non-Mapping, clés numériques,
  booléennes, `null` ou sous-classes non exactes de `str`, et confirmer le refus.
- [ ] **Différé :** omettre chaque sous-objet facultatif et comparer son défaut;
  distinguer chaque absence de `null`, scalaire ou liste explicite.
- [ ] **Différé :** fournir des objets valides à `Requirements` et `CostProfile`
  puis vérifier les défauts seulement pour le sentinel d’absence.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, lecture ou traitement de média ou
  instance distante; rien de cela n’est exécuté pendant J91.

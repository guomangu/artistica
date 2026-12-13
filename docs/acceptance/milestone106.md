# Grille d’acceptation statique — exigences de dépendance J106

Cette grille vérifie statiquement l’alignement de `PluginRequirement` avec
`transform-contract.schema.json` et le parsing des dépendances de manifeste.
Une case cochée rapporte une lecture ou un constat de revue, pas une preuve
comportementale.

Aucun test, build, installation, import/runtime OWOW, plugin, API, connexion
Vast, GPU ou média n’a été exécuté.

## Contrat et revue statique

- [x] Les deux définitions existantes, `adapter-manifest.schema.json`
  `$defs.dependency` et `transform-contract.schema.json`
  `$defs.packageRequirement`, exigent `name` comme chaîne de 1 à 160
  caractères; `version_constraint` est une chaîne optionnelle de 0 à 200
  caractères, `purpose` une chaîne optionnelle de 0 à 1000 caractères, et
  `optional` un booléen par défaut `false`. La revue statique/JSON confirme
  que ces deux définitions sont identiques; cela ne valide pas les handlers.
- [x] La lecture statique du diff de `graph/types.py` confirme que
  `PluginRequirement` rejette les noms vides, types incorrects et longueurs
  excessives, valide les deux chaînes optionnelles, et exige un booléen exact
  pour `optional`.
- [x] L’omission de `version_constraint` ou `purpose` reste distincte d’une
  chaîne vide; les `null` explicites et types incorrects sont rejetés, et
  `to_dict`/`from_dict` préservent vide/absence pour ces deux chaînes.
  L’omission de `optional` dans le mapping donne `false`, et `to_dict` émet
  cette valeur booléenne.
- [x] Le parser du manifeste réutilise `PluginRequirement.from_dict` sans
  validation redondante du nom; l’audit DB confirme qu’aucune migration de
  schéma n’est nécessaire.
- [x] `version_constraint` reste une déclaration de métadonnée : J106 ne la
  fait pas appliquer par le planner ni le runtime et ne change pas la
  sélection/résolution d’une dépendance.
- [x] Le changement backend est limité aux parseurs/sérialisation concernés;
  les schémas ne changent pas et aucune dépendance nouvelle n’est ajoutée.
- [x] La revue frontend confirme que `plugin-development.md` documente les
  règles des champs et que `framework-readiness.md` garde les autres constats
  J105 ouverts; aucune conformité globale n’est revendiquée.

## Limites de portée et readiness

- [x] Les écarts J105 hors de `PluginRequirement` restent à traiter séparément :
  l’application des `version_constraint`, la différence de sémantique
  `network/gpu=optional`, les formats/capacités de manifeste sans opération et
  les contraintes restantes du parser `TransformContract`.
- [x] La revue frontend maintient readiness **NON ÉVALUÉE**, le gate non coché
  et les validations comportementales `DEFERRED_USER`; une correction de
  parsing ne démontre pas la conformité du plugin ni son comportement.
- [x] Les vérifications comportementales `from_dict`/`to_dict`, du manifeste,
  des erreurs et du runtime restent `DEFERRED_USER` jusqu’à l’ouverture
  autorisée de la phase de tests.
- [x] Le code a été revu seulement; aucune validation comportementale n’a été
  faite. J106 n’ajoute ni code de test ni exécution, et aucun traitement média
  n’a lieu.

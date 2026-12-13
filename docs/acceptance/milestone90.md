# Grille d’acceptation statique — chaînes scalaires exactes J90

Cette grille décrit les 24 conversions textuelles ciblées dans les chemins
`from_dict` de `owow.graph.types`. Elle distingue les garanties visibles en
lecture statique des vérifications comportementales reportées; ce document
n’est pas une suite de tests.

Le futur essai concret reste soumis à un plafond cumulatif strict de **5,00 USD
tout compris**, dépenses historiques, devis de la nouvelle session et réserve
inclus. Aucun devis, instance, modèle ou média n’est utilisé pendant J90; la
grille de préparation du framework n’est pas déclarée passée.

## Champs couverts

| Modèle | Champs issus d’un mapping | Présence ou défaut préservé |
| --- | --- | --- |
| `Artifact` | `schema_version`, `artifact_id`, `kind`, `media_type`, `format`, `uri`, `owner`, `overwrite_policy`, `created_at` (9) | Tous restent requis via leurs indexations actuelles |
| `Provenance` | `origin` (1) | Facultatif; `unknown` uniquement si absent |
| `PluginRef` | `plugin_id`, `version` (2) | Tous deux restent requis |
| `ArtifactPort` | `port_id` (1) | Reste requis |
| `PluginRequirement` | `name` (1) | Reste requis |
| `Requirements` | `network`, `gpu` (2) | `not_required` uniquement lorsque le champ est absent |
| `Reversibility` | `loss_profile` (1) | Reste requis |
| `ExecutionProfile` | `output_policy` (1) | Reste requis |
| `TransformContract` | `schema_version`, `contract_id`, `version`, `direction` (4) | Tous restent requis |
| `PluginDescriptor` | `plugin_id`, `version` (2) | Tous deux restent requis |

Le total est de 24 champs. Pour chacun, le mapping doit fournir une chaîne dont
`type(value) is str`. Une chaîne acceptée est retournée telle quelle. Aucun
nettoyage, normalisation, troncature ou conversion n’est ajouté. Les types et
contraintes existants des schémas ne changent pas.

## Critères vérifiés par revue statique

- [x] `_require_string(value, field_name)` rejette tout type autre que `str`
  exact et retourne la valeur originale sans transformation.
- [x] Les 24 champs du tableau sont protégés par ce contrôle au lieu de
  `str(value)`.
- [x] Les clés déjà requises continuent d’être lues par indexation; les
  valeurs numériques, booléennes ou `null` ne sont pas transformées en texte.
- [x] Les défauts facultatifs restent limités aux mêmes omissions :
  `Provenance.origin` vaut `unknown`, tandis que `Requirements.network` et
  `Requirements.gpu` valent `not_required`.
- [x] Les chaînes valides ne sont pas réécrites; les valeurs métier et les
  autres champs facultatifs qui n’avaient pas de cast ne sont pas resserrés.
- [x] Les schémas, le stockage, les enums et les règles de longueur ou de
  contenu restent hors de ce changement.
- [x] Les guides d’architecture et de développement décrivent le contrat de
  chaîne stricte et les défauts préservés.
- [x] Revue statique des 24 sites et `git diff --check` effectuée. Aucun test
  logiciel n’est ajouté ou exécuté pour J90.

## Vérifications comportementales différées

- [ ] **Différé :** fournir une chaîne valide à chacun des 24 champs et
  vérifier qu’elle est conservée exactement, y compris les espaces et Unicode.
- [ ] **Différé :** essayer booléens, nombres, `null`, listes et objets à
  chacun des 24 champs et vérifier le refus dans les chemins Mapping concernés.
- [ ] **Différé :** confirmer les omissions, indexations requises et défauts
  de `origin`, `network` et `gpu` par exécution des modèles.
- [ ] **Différé :** confirmer les chemins complets de chargement des artefacts,
  contrats, plugins et adaptateurs par exécution du framework.
- [ ] **Différé :** exécuter des tests, build, import/runtime OWOW, API ou
  SSH/Vast.ai, modèle, téléchargement, lecture ou traitement de média ou
  instance distante; rien de cela n’est exécuté pendant J90.

# Grille d’acceptation statique — limites de longueur du manifeste J65

Cette grille couvre l’alignement entre la normalisation locale du manifeste et
le schéma `project-manifest`. Elle est une revue documentaire/statique; elle
n’ajoute ni ne lance de tests logiciels. Les cases statiques cochées attestent
uniquement la revue intégrée; les vérifications comportementales restent
différées.

Le futur clip de l’artiste conserve un plafond de **5,00 USD tout compris**.
J65 ne lit ni ne traite de média et n’autorise aucune exécution distante.

## Contrat et revue statique

- [x] Les limites ci-dessous portent sur `maxLength` de chaque chaîne dans la
  liste; elles ne limitent pas le nombre (`minItems`/`maxItems`) d’éléments de
  ces listes.
- [x] `artifact_ids`, `checkpoint_ids` et `transform_run_ids` refusent tout
  élément chaîne dépassant 200 caractères (`maxLength: 200`), conformément au
  schéma.
- [x] `required_capabilities` et `excluded_plugins` refusent tout élément
  chaîne dépassant 160 caractères (`maxLength: 160`), conformément au schéma.
- [x] Dans chaque élément de `desired_outputs`,
  `required_capabilities` refuse chaque chaîne de plus de 160 caractères
  (`maxLength: 160` par chaîne); aucune limite de cardinalité n’est ajoutée,
  conformément au schéma.
- [x] Pour ces six collections, le normaliseur conserve les contraintes
  existantes de type liste, chaînes non vides et unicité; les limites sont
  appliquées à chaque élément sans coercition ni troncature.
- [x] Les limites sont imposées dans le normaliseur du manifeste sans modifier
  le helper générique partagé `_check_unique_strings` ni la validation d’autres
  collections qui utilisent ce helper.
- [x] Les chaînes conformes déjà présentes dans les manifestes restent
  inchangées; aucune migration ni normalisation destructive n’est introduite.
- [x] Le normaliseur de stockage, les six bornes du schéma
  `project-manifest.schema.json` et la documentation opérateur sont concordants.
- [x] Le benchmark conceptuel s’appuie sur les contraintes de longueur et
  d’unicité de Draft 2020-12 (`python-jsonschema`); licence MIT vérifiée,
  sans dépendance ni code repris.
- [x] La revue intégrée utilise seulement `git diff --check` et une lecture
  statique des sources/documents pertinents; elle ne revendique pas de preuve
  comportementale.

## Vérifications comportementales différées

- [ ] **Différé :** chaque propriété accepte les longueurs exactement égales à
  sa borne et refuse une chaîne d’un caractère au-delà, sans troncature.
- [ ] **Différé :** listes non-listes, éléments non textuels, chaînes vides et
  doublons restent refusés pour ces propriétés.
- [ ] **Différé :** les valeurs conformes de manifestes historiques sont
  conservées sans changement lors de leur lecture/normalisation.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement ou traitement média. Ces actions sont hors du
  périmètre de développement J65.

# Grille d’acceptation statique — URI de provenance distante J69

Cette grille consigne la revue statique des contrats et du code intégré. Elle
n’ajoute ni ne lance de tests logiciels; les cas de comportement restent
différés. J69 vérifie seulement la syntaxe déclarée d’URI et n’effectue aucune
résolution réseau, inspection de fichiers, validation de licence ou vérification
des assets.

Le futur test média de l’artiste reste bloqué pendant le développement. Son
budget total, modèles, licences, téléchargements, transferts, revue et
corrections inclus, reste limité à **5,00 USD tout compris**.

## Portée et résultat du prévol

- [x] Le périmètre URI est l’union des `component_id` référencés par au moins
  un stage `execution.mode=remote`; chaque composant est traité une seule fois.
- [x] Les composants uniquement locaux ou non référencés restent hors de ce
  contrôle. Le champ `source_uri` des artefacts et les autres contrats ne sont
  pas affectés.
- [x] Pour un composant distant référencé, `version`, `license`, `source_uri`
  et `sha256` restent des déclarations obligatoires non vides pour passer
  `component_provenance`; `cache_status=verified` ne dispense pas de ces champs.
- [x] Une URI absente, `null`, vide ou composée d’espaces reste le blocker
  actionnable J68 `component_provenance_incomplete`; elle n’est pas reclassée
  comme URI malformée.
- [x] Une valeur `source_uri` non vide relative ou syntaxiquement invalide sur
  un composant distant référencé ajoute le blocker actionnable
  `component_source_uri_invalid` (code CLI `1`). Les schémas URI ne sont pas
  allowlistés : `https`, `oci`, `urn` et les schémas futurs sont admis s’ils
  forment une URI absolue syntaxiquement valide.
- [x] Le check `component_provenance` est déclaré passé uniquement quand les
  références distantes sont résolues sans provenance incomplète ni URI
  invalide; des références absentes/ambiguës ne produisent pas de faux succès.
- [x] Le prévol active `FormatChecker` pour la vérification sémantique
  remote-only. L’extra optionnel `remote-preflight` comprend
  `rfc3986-validator`, qui fournit le validateur URI attendu.
- [x] Si le checker URI n’est pas enregistré ou échoue de façon inattendue,
  le prévol échoue fermé avec `schema_validator_unavailable` (erreur CLI `2`);
  l’absence de dépendance ne peut pas faire passer l’URI comme valide.
- [x] Aucune résolution DNS, requête réseau, API fournisseur, inspection du
  système de fichiers, vérification juridique ou calcul/hash d’asset n’est
  effectué. Les champs restent déclaratifs.

## Contrats, classification et documentation

- [x] Le schéma garde `source_uri` permissif pour les brouillons, champs
  absents/nulls/blancs et composants hors périmètre; la règle URI est limitée
  au prévol des composants référencés par un stage distant. Le template conserve
  les champs à préparer sans imposer de schéma URI global.
- [x] Les deux blockers J69/J68 sont allowlistés; `component_source_uri_invalid`
  est actionnable et `schema_validator_unavailable` reste une erreur. La
  partition CLI erreurs/actions demeure exhaustive et disjointe, et J67/J68
  restent présents.
- [x] README, runbook, template, schéma et prévol décrivent le même périmètre,
  les codes de blocage et l’absence de résolution réseau. Le runbook cite RFC
  3986 et CycloneDX comme références conceptuelles de syntaxe/URI à schémas
  libres; aucun code ni dépendance de ces projets n’est repris.
- [x] Revue statique intégrée effectuée par lecture du code, des docs et
  contrats; `git diff --check`, AST et parsing JSON sont les contrôles permis.
  Aucun comportement à l’exécution n’est revendiqué.

## Vérifications comportementales différées

- [ ] **Différé :** des valeurs `https`, `oci`, `urn` et d’autres schémas
  absolus syntaxiquement valides passent; une URI relative ou malformée non
  vide produit `component_source_uri_invalid` et le code CLI `1`.
- [ ] **Différé :** une valeur absente/nulle/vide/blanche produit uniquement
  `component_provenance_incomplete` pour ce champ; une provenance complète et
  une URI valide permettent le check `component_provenance`.
- [ ] **Différé :** les composants locaux/non référencés et les URI d’artefacts
  ne sont pas touchés; `cache_status=verified` reste soumis à provenance.
- [ ] **Différé :** un checker URI indisponible ou en erreur bloque avec
  `schema_validator_unavailable` et le code `2`; aucune validation réseau/DNS
  n’a lieu.
- [ ] **Différé :** tests automatisés, build, import/runtime OWOW, API/Vast,
  SSH, modèle, téléchargement, média, conversion ou instance; ces actions
  restent hors du développement de J69.

Sources conceptuelles : [RFC 3986, section 4.3](https://www.rfc-editor.org/rfc/rfc3986#section-4.3),
[CycloneDX 1.7](https://cyclonedx.org/docs/1.7/json/) et
[documentation jsonschema sur les formats](https://python-jsonschema.readthedocs.io/en/latest/validate/).
